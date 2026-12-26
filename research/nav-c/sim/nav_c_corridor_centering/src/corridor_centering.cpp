#include "nav2_mppi_controller/critic_function.hpp"
#include "nav2_costmap_2d/cost_values.hpp"
#include "tf2/utils.h"
#include "tf2_geometry_msgs/tf2_geometry_msgs.hpp"
#include "pluginlib/class_list_macros.hpp"
#include "corridor_geometry.hpp"
#include <limits>

namespace mppi::critics {
class CorridorCenteringCritic : public CriticFunction {
 public:
  void initialize() override {
    auto getParam=parameters_handler_->getParamGetter(name_);
    getParam(weight_, "cost_weight", 16.0f);
    RCLCPP_INFO(logger_, "CorridorCenteringCritic loaded (original corridor + optional wall clearance)");
  }
  void score(CriticData& data) override {
    if (!enabled_ || !costmap_ || data.fail_flag || !costmap_ros_->isCurrent()) {
      wall_side_=0; return;
    }
    if (scoreCorridor(data)) {wall_side_=0; return;}
    scoreWall(data);
  }
 private:
  bool scoreCorridor(CriticData& data) {
    using namespace corridor_centering;
    if (!enabled_ || !costmap_ || data.fail_flag || !costmap_ros_->isCurrent()) return false;
    const auto& pose=data.state.pose.pose;
    const double px=pose.position.x, py=pose.position.y;
    const double yaw=tf2::getYaw(pose.orientation), co=std::cos(yaw), si=std::sin(yaw);
    const auto& path=data.path;
    const size_t n=path.x.size();
    if(n<3 || std::hypot(path.x(n-1)-px,path.y(n-1)-py)<0.6) return false;
    // MPPI holds its costmap mutex while evaluating critics.
    std::array<double,5> left{},right{};
    const double step=std::min(0.025,costmap_->getResolution()*0.5);
    if(!(step>0)) return false;
    for(size_t i=0;i<xs.size();++i){
      for(int sign: {1,-1}){
        bool found=false;
        for(double d=0;d<=1.05;d+=step){
          const double y=sign*d;
          unsigned int mx,my;
          if(!costmap_->worldToMap(px+co*xs[i]-si*y,py+si*xs[i]+co*y,mx,my)) return false;
          const auto cost=costmap_->getCost(mx,my);
          if(cost==nav2_costmap_2d::NO_INFORMATION) return false;
          if(cost==nav2_costmap_2d::LETHAL_OBSTACLE){
            // Approximate the near face of the occupied cell, not inflation.
            (sign>0?left:right)[i]=y; found=true; break;
          }
        }
        if(!found) return false;
      }
    }
    Corridor c{};
    if(!detect(left,right,c)) return false;
    // A diagonal robot needs more width than a parallel robot.
    const double ca=1.0/std::hypot(1.0,c.a), sa=c.a*ca;
    const auto footprint=costmap_ros_->getRobotFootprint();
    double min_proj=std::numeric_limits<double>::infinity(), max_proj=-min_proj;
    for(const auto& p:footprint){const double q=-sa*p.x+ca*p.y; min_proj=std::min(min_proj,q); max_proj=std::max(max_proj,q);}
    if(footprint.size()<3 || c.width-(max_proj-min_proj)<0.06) return false;
    // Require a local path heading parallel to the corridor, in either direction.
    size_t nearest=0; double best=std::numeric_limits<double>::infinity();
    for(size_t k=0;k<n;++k){const double d=std::hypot(path.x(k)-px,path.y(k)-py); if(d<best){best=d;nearest=k;}}
    if(best>0.35) return false;
    const double ax=path.x(nearest),ay=path.y(nearest);
    size_t j=nearest+1;
    for(;j<n;++j) if(std::hypot(path.x(j)-ax,path.y(j)-ay)>=0.35) break;
    if(j==n) return false;
    const double dx=path.x(j)-ax,dy=path.y(j)-ay;
    const double heading=yaw+std::atan(c.a);
    const double tangent=std::abs((dx*std::cos(heading)+dy*std::sin(heading))/std::hypot(dx,dy));
    if(tangent<0.94) return false;
    // Disable in visible turns: check a second path segment if available.
    size_t k=j+1;
    for(;k<n;++k) if(std::hypot(path.x(k)-path.x(j),path.y(k)-path.y(j))>=0.25) break;
    if(k<n){const double u=path.x(k)-path.x(j),v=path.y(k)-path.y(j); if(std::abs((u*std::cos(heading)+v*std::sin(heading))/std::hypot(u,v))<0.90) return false;}
    if(auto node=parent_.lock()){
      RCLCPP_INFO_THROTTLE(logger_,*node->get_clock(),2000,"CorridorCentering active: width=%.2f m offset=%.2f m",c.width,c.b/std::hypot(1.0,c.a));
    }
    const auto& tr=data.trajectories;
    if(tr.x.shape(1)==0 || !(data.model_dt>0)) return false;
    const size_t steps=std::min(tr.x.shape(1),std::max<size_t>(1,static_cast<size_t>(std::ceil(0.8/data.model_dt))));
    for(size_t i=0;i<tr.x.shape(0);++i){
      double total=0;
      for(size_t t=0;t<steps;++t){
        const double wx=tr.x(i,t)-px,wy=tr.y(i,t)-py;
        const double x=co*wx+si*wy,y=-si*wx+co*wy;
        // Fade to zero beyond the observed wall section; do not extend walls indefinitely.
        const double fade=std::clamp((0.55-std::abs(x))/0.15,0.0,1.0);
        const double e=std::max(0.0,std::abs(error(c,x,y))-0.025);
        total+=fade*e;
      }
      data.costs(i)+=static_cast<float>(std::min(2.5,std::max(0.0,static_cast<double>(weight_))*total/steps));
    }
    return true;
  }
  // Fallback only when the original narrow-corridor scorer is inactive.
  // All distances are relative to the padded footprint and lethal cells.
  void scoreWall(CriticData& data) {
    using namespace corridor_centering;
    const auto& pose=data.state.pose.pose;
    const double px=pose.position.x, py=pose.position.y;
    const double yaw=tf2::getYaw(pose.orientation), co=std::cos(yaw), si=std::sin(yaw);
    const auto& path=data.path;
    const size_t n=path.x.size();
    const auto& tr=data.trajectories;
    if(n<3 || std::hypot(path.x(n-1)-px,path.y(n-1)-py)<0.6 ||
       tr.x.shape(1)==0 || !(data.model_dt>0)) {wall_side_=0; return;}
    const auto footprint=costmap_ros_->getRobotFootprint();
    const double step=std::min(0.025,costmap_->getResolution()*0.5);
    if(footprint.size()<3 || !(step>0)) {wall_side_=0; return;}
    auto ray=[&](double x,int side,double limit,double& hit)->int {
      // 1=lethal hit, 0=clear to limit, -1=unknown/outside.
      for(double d=0;;d=std::min(limit,d+step)) {
        const double y=side*d;
        unsigned int mx,my;
        if(!costmap_->worldToMap(px+co*x-si*y,py+si*x+co*y,mx,my)) return -1;
        const auto cost=costmap_->getCost(mx,my);
        if(cost==nav2_costmap_2d::NO_INFORMATION) return -1;
        if(cost==nav2_costmap_2d::LETHAL_OBSTACLE) {hit=side*std::max(0.0,d-step);return 1;}
        if(d>=limit) return 0;
      }
    };
    auto gap=[&](const Line& l,int side,double x,double y,double delta_yaw) {
      const double norm=std::hypot(1.0,l.a);
      const double c=std::cos(delta_yaw),s=std::sin(delta_yaw);
      double support=-std::numeric_limits<double>::infinity();
      for(const auto& p:footprint) {
        const double rx=c*p.x-s*p.y,ry=s*p.x+c*p.y;
        support=std::max(support,side*(ry-l.a*rx)/norm);
      }
      return side*(l.b-y+l.a*x)/norm-support;
    };
    Line selected{};
    int selected_side=0;
    double selected_gap=0.0;
    for(int side:{1,-1}) {
      // Three contiguous stations along the flank reject isolated corner cells.
      std::array<double,3> h{};
      bool ok=true;
      for(size_t j=0;j<h.size();++j) {
        if(ray(xs[j+1],side,0.65,h[j])!=1) {ok=false;break;}
      }
      if(!ok) continue;
      Line l{(h[2]-h[0])/0.45,(h[0]+h[1]+h[2])/3.0};
      if(std::abs(l.a)>0.45 || std::abs(h[1]-l.b)>0.035 || side*l.b<=0) continue;
      const double g=gap(l,side,0,0,0);
      // Hysteresis: start at 10 cm, continue until 15 cm, if geometry remains valid.
      if(g<0.0 || g>=(wall_side_==side?0.15:0.10)) continue;
      // Require actual room on the other side, along the entire robot length.
      // No forced offset in tight two-wall passages or unknown/out-of-map cells.
      double reach=0.60;
      for(const auto& p:footprint) reach=std::max(reach,-side*p.y+0.15+std::max(0.0,0.15-g));
      for(double x:xs) {
        double unused=0;
        if(ray(x,-side,reach,unused)!=0) {ok=false;break;}
      }
      if(!ok) continue;
      if(selected_side!=0) {wall_side_=0;return;}
      selected=l;selected_side=side;selected_gap=g;
    }
    wall_side_=selected_side;
    if(!wall_side_) return;
    if(auto node=parent_.lock()) {
      RCLCPP_INFO_THROTTLE(logger_,*node->get_clock(),2000,
        "WallClearance active: %s gap=%.2f m target=0.15 m",
        wall_side_>0?"LEFT":"RIGHT",selected_gap);
    }
    const size_t steps=std::min(tr.x.shape(1),std::max<size_t>(1,static_cast<size_t>(std::ceil(0.8/data.model_dt))));
    for(size_t i=0;i<tr.x.shape(0);++i) {
      double total=0;
      for(size_t t=0;t<steps;++t) {
        const double wx=tr.x(i,t)-px,wy=tr.y(i,t)-py;
        const double x=co*wx+si*wy,y=-si*wx+co*wy;
        const double along=(x+selected.a*y)/std::hypot(1.0,selected.a);
        // Fade beyond the observed wall segment rather than extrapolating forever.
        const double fade=std::clamp((0.55-std::abs(along))/0.25,0.0,1.0);
        const double g=gap(selected,wall_side_,x,y,tr.yaws(i,t)-yaw);
        total+=fade*std::max(0.0,0.15-g);
      }
      // Soft, bounded cost only; never command motion or override collision checks.
      data.costs(i)+=static_cast<float>(std::min(3.0,24.0*total/steps));
    }
  }
  int wall_side_{0};
  float weight_{16.0f};
};
}
PLUGINLIB_EXPORT_CLASS(mppi::critics::CorridorCenteringCritic,mppi::critics::CriticFunction)
