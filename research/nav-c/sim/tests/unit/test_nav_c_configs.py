import ast
import importlib.util
import math
import pathlib
import re
import unittest
import xml.etree.ElementTree as ET

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

NAV_C_ROOT = pathlib.Path(__file__).resolve().parents[2]
PKG_ROOT = NAV_C_ROOT / 'nav_c_navigation'


def load_yaml_no_duplicates(path: pathlib.Path):
    if yaml is None:
        raise unittest.SkipTest('PyYAML is not installed')

    class UniqueKeyLoader(yaml.SafeLoader):
        pass

    def construct_mapping(loader, node, deep=False):
        seen_raw = set()
        for key_node, _ in node.value:
            if key_node.tag != 'tag:yaml.org,2002:merge':
                raw_key = loader.construct_object(key_node, deep=deep)
                if raw_key in seen_raw:
                    raise ValueError(f'Duplicate YAML key {raw_key!r} in {path}')
                seen_raw.add(raw_key)
        loader.flatten_mapping(node)
        mapping = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            mapping[key] = loader.construct_object(value_node, deep=deep)
        return mapping

    UniqueKeyLoader.add_constructor(
        yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
        construct_mapping,
    )
    with path.open('r', encoding='utf-8') as f:
        return yaml.load(f, Loader=UniqueKeyLoader)


class TestNavCConfigs(unittest.TestCase):
    def test_yaml_files_valid_and_unique_keys(self):
        yaml_files = [
            PKG_ROOT / 'config' / 'nav2_params_mppi_corridor.yaml',
            PKG_ROOT / 'config' / 'nav2_params_mppi_omni.yaml',
            PKG_ROOT / 'config' / 'slam_toolbox_online_async.yaml',
            PKG_ROOT / 'config' / 'nav2_view.rviz',
            NAV_C_ROOT / 'docker' / 'docker-compose.yml',
        ]
        for yfile in yaml_files:
            with self.subTest(file=yfile.name):
                data = load_yaml_no_duplicates(yfile)
                self.assertIsInstance(data, dict)

    def test_nav2_holonomic_youbot_contract(self):
        cfg = load_yaml_no_duplicates(PKG_ROOT / 'config' / 'nav2_params_mppi_corridor.yaml')

        # AMCL omnidirectional model + front_scan
        amcl = cfg['amcl']['ros__parameters']
        self.assertEqual(amcl['robot_model_type'], 'nav2_amcl::OmniMotionModel')
        self.assertEqual(amcl['base_frame_id'], 'base_footprint')
        self.assertEqual(amcl['odom_frame_id'], 'odom')
        self.assertEqual(amcl['global_frame_id'], 'map')
        self.assertEqual(amcl['scan_topic'], 'front_scan')

        # Final MPPI Omni controller and optional clearance critic
        mppi = cfg['controller_server']['ros__parameters']['FollowPath']
        self.assertEqual(mppi['plugin'], 'nav2_mppi_controller::MPPIController')
        self.assertEqual(mppi['motion_model'], 'Omni')
        self.assertLess(mppi['vx_min'], 0.0)
        self.assertGreater(mppi['vx_max'], 0.0)
        self.assertGreater(mppi['vy_max'], 0.0)
        self.assertIn('CorridorCenteringCritic', mppi['critics'])
        self.assertTrue(mppi['ObstaclesCritic']['consider_footprint'])
        self.assertTrue(cfg['planner_server']['ros__parameters']['GridBased']['allow_unknown'])
        self.assertIn('collision_monitor', cfg)
        bt = cfg['bt_navigator']['ros__parameters']['default_nav_to_pose_bt_xml']
        self.assertTrue((NAV_C_ROOT / bt.removeprefix('/nav-c/')).is_file())

        # Holonomic velocity smoother preserves Y velocity & acceleration
        vs = cfg['velocity_smoother']['ros__parameters']
        self.assertGreater(vs['max_velocity'][1], 0.0)
        self.assertLess(vs['min_velocity'][1], 0.0)
        self.assertGreater(vs['max_accel'][1], 0.0)
        self.assertLess(vs['max_decel'][1], 0.0)

        # Costmaps use rectangular footprint, no conflicting robot_radius, safe inflation
        for name in ('local_costmap', 'global_costmap'):
            cm = cfg[name][name]['ros__parameters']
            self.assertEqual(cm['robot_base_frame'], 'base_footprint')
            self.assertIn('footprint', cm)
            self.assertNotIn('robot_radius', cm)
            self.assertNotIn('radius', cm)
            self.assertGreaterEqual(cm['inflation_layer']['inflation_radius'], 0.4)
            self.assertEqual(cm['obstacle_layer']['front_scan']['topic'], 'front_scan')
            self.assertEqual(cm['obstacle_layer']['rear_scan']['topic'], 'rear_scan')

        # No deprecated Humble recoveries_server
        self.assertNotIn('recoveries_server', cfg)
        self.assertIn('behavior_server', cfg)

    def test_slam_toolbox_contract(self):
        cfg = load_yaml_no_duplicates(PKG_ROOT / 'config' / 'slam_toolbox_online_async.yaml')
        params = cfg['slam_toolbox']['ros__parameters']
        self.assertEqual(params['map_frame'], 'map')
        self.assertEqual(params['odom_frame'], 'odom')
        self.assertEqual(params['base_frame'], 'base_footprint')
        self.assertEqual(params['scan_topic'], '/front_scan')
        self.assertEqual(params['mode'], 'mapping')

    def test_cartographer_lua_contract(self):
        lua_text = (PKG_ROOT / 'config' / 'cartographer_2d.lua').read_text(encoding='utf-8')
        self.assertEqual(lua_text.count('{'), lua_text.count('}'))
        required_snippets = [
            'include "map_builder.lua"',
            'include "trajectory_builder.lua"',
            'map_frame = "map"',
            'tracking_frame = "base_footprint"',
            'published_frame = "odom"',
            'provide_odom_frame = false',
            'use_odometry = true',
            'num_laser_scans = 2',
            'TRAJECTORY_BUILDER_2D.use_imu_data = false',
            'TRAJECTORY_BUILDER_2D.use_online_correlative_scan_matching = true',
            'return options',
        ]
        for snippet in required_snippets:
            with self.subTest(snippet=snippet):
                self.assertIn(snippet, lua_text)

    def test_package_xml_valid(self):
        tree = ET.parse(PKG_ROOT / 'package.xml')
        root = tree.getroot()
        self.assertEqual(root.tag, 'package')
        self.assertEqual(root.findtext('name'), 'nav_c_navigation')
        deps = {el.text for el in root.findall('exec_depend')}
        for expected in ('cartographer_ros', 'slam_toolbox', 'nav2_bringup', 'nav2_simple_commander'):
            self.assertIn(expected, deps)

    def test_python_files_parse_and_launch_entry_points(self):
        launch_files = list((PKG_ROOT / 'launch').glob('*.launch.py'))
        self.assertGreaterEqual(len(launch_files), 5)
        for lf in launch_files:
            with self.subTest(launch_file=lf.name):
                tree = ast.parse(lf.read_text(encoding='utf-8'), filename=str(lf))
                fn_names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
                self.assertIn('generate_launch_description', fn_names)

        for sf in (PKG_ROOT / 'scripts').glob('*.py'):
            with self.subTest(script=sf.name):
                ast.parse(sf.read_text(encoding='utf-8'), filename=str(sf))

    def test_send_nav_goal_helpers(self):
        script_path = PKG_ROOT / 'scripts' / 'send_nav_goal.py'
        spec = importlib.util.spec_from_file_location('send_nav_goal', script_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        qx, qy, qz, qw = mod.yaw_to_quaternion(math.pi / 2.0)
        self.assertAlmostEqual(qx, 0.0)
        self.assertAlmostEqual(qy, 0.0)
        self.assertAlmostEqual(qz, math.sqrt(0.5), places=6)
        self.assertAlmostEqual(qw, math.sqrt(0.5), places=6)

        self.assertEqual(mod.parse_waypoint('1.5,-2.0'), (1.5, -2.0, 0.0))
        self.assertEqual(mod.parse_waypoint('1.5, -2.0, 0.5'), (1.5, -2.0, 0.5))
        with self.assertRaises(ValueError):
            mod.parse_waypoint('only_one')

        args = mod.build_parser().parse_args(['--x', '2.0', '--y', '-1.0', '--wait-for-amcl'])
        self.assertEqual((args.x, args.y, args.wait_for_amcl), (2.0, -1.0, True))

    def test_unix_lf_line_endings_for_linux_container_files(self):
        targets = (
            list((NAV_C_ROOT / 'scripts').glob('*.sh'))
            + list((NAV_C_ROOT / 'patches').glob('*.diff'))
            + list((PKG_ROOT / 'scripts').glob('*.py'))
            + [NAV_C_ROOT / 'docker' / 'Dockerfile']
        )
        self.assertGreaterEqual(len(targets), 6)
        for path in targets:
            with self.subTest(file=str(path.relative_to(NAV_C_ROOT))):
                raw = path.read_bytes()
                self.assertNotIn(b'\r\n', raw, f'{path} contains CRLF line endings')

    def test_setup_sim_pinned_commit_and_patches(self):
        setup_text = (NAV_C_ROOT / 'scripts' / 'setup_sim.sh').read_text(encoding='utf-8')
        self.assertIn('53d1ca9c6b9d8e32d7659689757913df59329656', setup_text)
        patches = sorted(p.name for p in (NAV_C_ROOT / 'patches').glob('*.diff'))
        self.assertEqual(
            patches,
            ['01-laser-frame.diff', '02-wheel-friction.diff', '03-package-deps.diff'],
        )
        for p in (NAV_C_ROOT / 'patches').glob('*.diff'):
            text = p.read_text(encoding='utf-8')
            self.assertRegex(text, re.compile(r'diff -ruN a/(youbot_description|youbot_gazebo)/'))


if __name__ == '__main__':
    unittest.main()
