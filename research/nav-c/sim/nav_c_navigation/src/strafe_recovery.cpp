#include <cmath>
#include <algorithm>
#include <memory>

#include "nav2_behaviors/timed_behavior.hpp"
#include "nav2_msgs/action/drive_on_heading.hpp"
#include "geometry_msgs/msg/pose2_d.hpp"
#include "pluginlib/class_list_macros.hpp"

namespace nav_c_navigation
{

using Action = nav2_msgs::action::DriveOnHeading;
using nav2_behaviors::Status;

class StrafeRecovery
  : public nav2_behaviors::TimedBehavior<Action>
{
public:

  Status onRun(
    const std::shared_ptr<const Action::Goal> goal) override
  {
    distance_ = std::abs(goal->target.x);
    speed_ = std::abs(goal->speed);

    if (distance_ <= 0.0 || distance_ > 0.30 ||
        speed_ <= 0.0 || speed_ > 0.10 + 1e-6 ||
        goal->target.y != 0.0 ||
        goal->target.z != 0.0)
    {
      return Status::FAILED;
    }

    direction_ =
      behavior_name_ == "strafe_left" ? 1.0 : -1.0;

    speed_ = std::min(speed_, 0.10);

    deadline_ = clock_->now() +
      rclcpp::Duration(goal->time_allowance);

    if (!nav2_util::getCurrentPose(
        start_, *tf_, global_frame_,
        robot_base_frame_, transform_tolerance_))
    {
      return Status::FAILED;
    }


    start_yaw_ = tf2::getYaw(start_.pose.orientation);

    if (behavior_name_ == "strafe_adaptive") {
      const double left = availableDistance(1.0);
      const double right = availableDistance(-1.0);

      RCLCPP_INFO(
        logger_,
        "Adaptive clearance: LEFT=%.3f RIGHT=%.3f",
        left, right);

      const double best = std::max(left, right);

      if (best < 0.15 - 1e-6) {
        RCLCPP_WARN(
          logger_, "Adaptive strafe: insufficient space");
        return Status::FAILED;
      }

      direction_ = left >= right ? 1.0 : -1.0;

      distance_ = std::min(
        distance_, std::min(0.25, best - 0.05));

      RCLCPP_INFO(
        logger_,
        "Adaptive selected %s: %.3f m",
        direction_ > 0 ? "LEFT" : "RIGHT",
        distance_);
    }


    RCLCPP_INFO(
      logger_, "Strafe %s: %.2f m",
      direction_ > 0 ? "LEFT" : "RIGHT",
      distance_);

    return Status::SUCCEEDED;
  }

  Status onCycleUpdate() override
  {
    if (clock_->now() >= deadline_) {
      RCLCPP_WARN(logger_, "Strafe failed: TIMEOUT");
      stopRobot();
      return Status::FAILED;
    }

    geometry_msgs::msg::PoseStamped current;

    if (!nav2_util::getCurrentPose(
        current, *tf_, global_frame_,
        robot_base_frame_, transform_tolerance_))
    {
      RCLCPP_WARN(logger_, "Strafe failed: TF ERROR");
      stopRobot();
      return Status::FAILED;
    }

    const double yaw =
      tf2::getYaw(current.pose.orientation);

    if (std::abs(std::remainder(
        yaw - start_yaw_, 2.0 * 3.141592653589793))
        > 0.15)
    {
      RCLCPP_WARN(logger_, "Strafe failed: YAW CHANGED %.3f rad",
        std::remainder(yaw - start_yaw_, 2.0 * 3.141592653589793));
      stopRobot();
      return Status::FAILED;
    }

    const double dx =
      current.pose.position.x - start_.pose.position.x;

    const double dy =
      current.pose.position.y - start_.pose.position.y;

    const double traveled = direction_ *
      (-std::sin(start_yaw_) * dx +
        std::cos(start_yaw_) * dy);

    auto feedback = std::make_shared<Action::Feedback>();
    feedback->distance_traveled =
      std::max(0.0, traveled);

    action_server_->publish_feedback(feedback);

    const double remaining = distance_ - traveled;

    if (remaining <= 0.01) {
      stopRobot();
      RCLCPP_INFO(logger_, "Strafe completed");
      return Status::SUCCEEDED;
    }

    // Check the swept footprint along the lateral path.
    const int steps = std::max(
      1, static_cast<int>(std::ceil(remaining / 0.025)));

    for (int i = 0; i <= steps; ++i) {
      const double d = direction_ *
        remaining * i / steps;

      geometry_msgs::msg::Pose2D pose;

      pose.x = current.pose.position.x -
        std::sin(yaw) * d;

      pose.y = current.pose.position.y +
        std::cos(yaw) * d;

      pose.theta = yaw;

      if (!collision_checker_->isCollisionFree(
          pose, i == 0))
      {
        stopRobot();

        RCLCPP_WARN(
          logger_, "Strafe blocked by costmap");

        return Status::FAILED;
      }
    }

    auto cmd =
      std::make_unique<geometry_msgs::msg::Twist>();

    cmd->linear.x = 0.0;

    cmd->linear.y = direction_ *
      std::min(speed_, std::max(0.02, remaining));

    cmd->angular.z = 0.0;

    vel_pub_->publish(std::move(cmd));

    return Status::RUNNING;
  }

private:

  double availableDistance(double direction)
  {
    double available = 0.0;

    for (int i = 0; i <= 12; ++i) {
      const double d = direction * i * 0.025;

      geometry_msgs::msg::Pose2D pose;

      pose.x = start_.pose.position.x -
        std::sin(start_yaw_) * d;

      pose.y = start_.pose.position.y +
        std::cos(start_yaw_) * d;

      pose.theta = start_yaw_;

      if (!collision_checker_->isCollisionFree(
          pose, i == 0))
      {
        break;
      }

      available = std::abs(d);
    }

    return available;
  }



  double direction_{1.0};
  double distance_{0.15};
  double speed_{0.10};
  double start_yaw_{0.0};

  geometry_msgs::msg::PoseStamped start_;
  rclcpp::Time deadline_{0, 0, RCL_ROS_TIME};
};

}

PLUGINLIB_EXPORT_CLASS(
  nav_c_navigation::StrafeRecovery,
  nav2_core::Behavior)
