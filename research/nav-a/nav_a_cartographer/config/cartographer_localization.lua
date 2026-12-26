include "cartographer_2d.lua"

TRAJECTORY_BUILDER.pure_localization_trimmer = {
  max_submaps_to_keep = 3,
}

POSE_GRAPH.optimize_every_n_nodes = 10

POSE_GRAPH.global_sampling_ratio = 0.03
POSE_GRAPH.global_constraint_search_after_n_seconds = 1e6

return options
