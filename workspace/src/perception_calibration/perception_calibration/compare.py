"""Compare two camera_info YAML files: focal lengths, principal point and distortion.

Use it to check a new calibration against a reference: the synthetic camera's truth, an earlier run,
or the factory calibration of a RealSense camera.
"""

import argparse
import sys

import yaml

INTRINSICS = ("fx", "fy", "cx", "cy")


def load_intrinsics(path):
    """Image size, fx, fy, cx, cy and distortion coefficients from a camera_info YAML file."""
    with open(path, encoding="utf-8") as file:
        data = yaml.safe_load(file)
    k = data["camera_matrix"]["data"]
    return {
        "width": data["image_width"],
        "height": data["image_height"],
        "fx": k[0],
        "fy": k[4],
        "cx": k[2],
        "cy": k[5],
        "dist": list(data["distortion_coefficients"]["data"]),
    }


def relative_errors(reference, candidate):
    """|candidate - reference| / reference for fx, fy, cx and cy; both must have the same image size."""
    reference_size = (reference["width"], reference["height"])
    candidate_size = (candidate["width"], candidate["height"])
    if reference_size != candidate_size:
        raise ValueError(f"image sizes differ: {reference_size} vs {candidate_size}")
    errors = {}
    for name in INTRINSICS:
        errors[name] = abs(candidate[name] - reference[name]) / reference[name]
    return errors


def main(argv=None):
    """CLI: print the comparison; exit code 0 if fx, fy, cx, cy all agree within the tolerance, else 1."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", help="camera_info YAML to compare against")
    parser.add_argument("candidate", help="camera_info YAML to check")
    parser.add_argument(
        "--tolerance", type=float, default=0.01, help="largest relative error allowed (default 0.01 = 1 %%)"
    )
    args = parser.parse_args(argv)

    reference = load_intrinsics(args.reference)
    candidate = load_intrinsics(args.candidate)
    try:
        errors = relative_errors(reference, candidate)
    except ValueError as error:
        print(f"FAIL: {error}")
        return 1

    print(f"{'':4}{'reference':>12}{'candidate':>12}{'error':>9}")
    for name in INTRINSICS:
        print(f"{name:4}{reference[name]:12.2f}{candidate[name]:12.2f}{100 * errors[name]:8.2f}%")
    print(f"dist reference {[round(value, 4) for value in reference['dist']]}")
    print(f"dist candidate {[round(value, 4) for value in candidate['dist']]}")

    passed = max(errors.values()) <= args.tolerance
    print(f"{'PASS' if passed else 'FAIL'} (tolerance {100 * args.tolerance:g} % on fx, fy, cx, cy)")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
