"""Checkerboard images: synthetic views of a known camera, and a board to print or show on a screen."""

import argparse
import math

import cv2
import numpy as np

BACKGROUND = 110  # grey around the board, so the board's white margin stays visible
EDGE_PX = 30  # every inner corner stays this far inside the image


def board_points(cols, rows, square):
    """Inner-corner positions on the board plane (z = 0) in metres, row by row."""
    points = np.zeros((cols * rows, 3), np.float32)
    for j in range(rows):
        for i in range(cols):
            points[j * cols + i] = (i * square, j * square, 0.0)
    return points


def board_texture(cols, rows, square_px):
    """Board image with (cols + 1) x (rows + 1) squares and a one-square white margin."""
    margin = square_px
    width = (cols + 1) * square_px + 2 * margin
    height = (rows + 1) * square_px + 2 * margin
    image = np.full((height, width), 255, np.uint8)
    for j in range(rows + 1):
        for i in range(cols + 1):
            if (i + j) % 2 == 0:
                x = margin + i * square_px
                y = margin + j * square_px
                image[y : y + square_px, x : x + square_px] = 0
    return image, margin


def rotation(ax, ay, az):
    """Rotation matrix Rx(ax) @ Ry(ay) @ Rz(az); angles in radians."""
    rx = np.array([[1, 0, 0], [0, math.cos(ax), -math.sin(ax)], [0, math.sin(ax), math.cos(ax)]])
    ry = np.array([[math.cos(ay), 0, math.sin(ay)], [0, 1, 0], [-math.sin(ay), 0, math.cos(ay)]])
    rz = np.array([[math.cos(az), -math.sin(az), 0], [math.sin(az), math.cos(az), 0], [0, 0, 1]])
    return rx @ ry @ rz


class BoardRenderer:
    """Renders the board in random poses, as seen by a camera with known intrinsics and distortion."""

    def __init__(self, cols, rows, square, k, dist, size, seed=0, noise=2.0):
        """Board of cols x rows inner corners, square side in metres; camera k (3x3), dist, size (w, h)."""
        self.cols = cols
        self.rows = rows
        self.square = square
        self.k = np.asarray(k, float).reshape(3, 3)
        self.dist = np.asarray(dist, float)
        self.size = size
        self.noise = noise
        self.rng = np.random.default_rng(seed)
        self.square_px = 60
        self.texture, self.margin = board_texture(cols, rows, self.square_px)
        self.map_x, self.map_y = self._distortion_maps()

    def _distortion_maps(self):
        """For each output pixel, the ideal pinhole pixel it shows; computed once, used by cv2.remap."""
        width, height = self.size
        xs, ys = np.meshgrid(np.arange(width, dtype=np.float32), np.arange(height, dtype=np.float32))
        pixels = np.stack([xs.ravel(), ys.ravel()], axis=1).reshape(-1, 1, 2)
        ideal = cv2.undistortPoints(pixels, self.k, self.dist, P=self.k).reshape(height, width, 2)
        return ideal[..., 0], ideal[..., 1]

    def random_pose(self):
        """Board rotation and translation in the camera frame, with every inner corner inside the image."""
        width, height = self.size
        corners = board_points(self.cols, self.rows, self.square)
        center = np.array([(self.cols - 1) * self.square / 2, (self.rows - 1) * self.square / 2, 0.0])
        while True:
            r = rotation(
                math.radians(self.rng.uniform(-40, 40)),
                math.radians(self.rng.uniform(-40, 40)),
                math.radians(self.rng.uniform(-25, 25)),
            )
            z = self.rng.uniform(0.3, 0.8)
            u = self.rng.uniform(0.2 * width, 0.8 * width)
            v = self.rng.uniform(0.2 * height, 0.8 * height)
            # Put the board centre on the ray through pixel (u, v) at depth z.
            target = np.array(
                [z * (u - self.k[0, 2]) / self.k[0, 0], z * (v - self.k[1, 2]) / self.k[1, 1], z]
            )
            t = target - r @ center
            pixels = (self.k @ (corners @ r.T + t).T).T
            pixels = pixels[:, :2] / pixels[:, 2:]
            inside = (pixels[:, 0] > EDGE_PX) & (pixels[:, 0] < width - EDGE_PX)
            inside &= (pixels[:, 1] > EDGE_PX) & (pixels[:, 1] < height - EDGE_PX)
            if inside.all():
                return r, t

    def render(self, r, t):
        """Mono8 image of the board at pose (r, t): pinhole warp, lens distortion, blur and sensor noise."""
        scale = self.square / self.square_px
        offset = (self.margin + self.square_px) * scale  # texture pixel of the first inner corner, in metres
        texture_to_board = np.array([[scale, 0, -offset], [0, scale, -offset], [0, 0, 1]])
        board_to_image = self.k @ np.column_stack((r[:, 0], r[:, 1], t))
        pinhole = cv2.warpPerspective(
            self.texture, board_to_image @ texture_to_board, self.size, borderValue=BACKGROUND
        )
        image = cv2.remap(pinhole, self.map_x, self.map_y, cv2.INTER_LINEAR, borderValue=BACKGROUND)
        image = cv2.GaussianBlur(image, (3, 3), 0)
        noisy = image + self.rng.normal(0, self.noise, image.shape)
        return np.clip(noisy, 0, 255).astype(np.uint8)

    def next_view(self):
        """A new random view of the board."""
        r, t = self.random_pose()
        return self.render(r, t)


def main():
    """CLI: write a board PNG to print or to show full screen next to a webcam."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--cols", type=int, default=8, help="inner corners per row (default 8)")
    parser.add_argument("--rows", type=int, default=6, help="inner corners per column (default 6)")
    parser.add_argument("--square-px", type=int, default=120, help="square side in pixels (default 120)")
    parser.add_argument("--out", default="board.png", help="output PNG (default board.png)")
    args = parser.parse_args()
    image, _ = board_texture(args.cols, args.rows, args.square_px)
    cv2.imwrite(args.out, image)
    print(f"{args.out}: {args.cols}x{args.rows} inner corners. Measure one square in metres for --square.")


if __name__ == "__main__":
    main()
