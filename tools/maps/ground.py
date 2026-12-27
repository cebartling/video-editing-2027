"""The ground: detailed lidar heights around the descent, and coarser heights out to the horizon.

Places are meters east and south of the northwest corner of the lidar.
"""
import math
from concurrent.futures import ThreadPoolExecutor

import numpy as np

FAR_CELL = 16  # meters between background heights
FAR_REACH = 16000  # meters from the middle of the lidar to the edge of the background
FADE = 120  # meters over which the lidar gives way to the background
USGS = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation"


class MapError(Exception):
    """A problem with the settings, the route or the ground."""


class Ground:
    def __init__(self, near, far, corner=(0, 0)):
        self.near, self.far, self.corner = near, far, corner

    def save(self, path):
        np.savez(path, near=self.near, far=self.far, corner=self.corner)

    @classmethod
    def load(cls, path):
        if not path.is_file():
            raise MapError(f"{path} not found; run fetch first")
        with np.load(path) as saved:
            return cls(saved["near"], saved["far"], tuple(saved["corner"].tolist()))

    def height(self, x, y):
        weight, far_x, far_y = self.split(x, y)
        return sample(self.near, x, y) * weight + sample(self.far, far_x, far_y) * (1 - weight)

    def split(self, x, y):
        """How much the lidar counts at a place, and where the place is in the background."""
        height, width = self.near.shape
        edge = np.minimum(np.minimum(x, width - 1 - x), np.minimum(y, height - 1 - y))
        return (np.clip(edge / FADE, 0, 1).astype("f4"),
                (x - width / 2 + FAR_REACH) / FAR_CELL, (y - height / 2 + FAR_REACH) / FAR_CELL)


def sample(grid, x, y):
    """Values between grid points."""
    x = np.clip(x, 0, grid.shape[1] - 1.01)
    y = np.clip(y, 0, grid.shape[0] - 1.01)
    column, row = x.astype("i4"), y.astype("i4")
    down, right = (y - row).astype("f4"), (x - column).astype("f4")
    if grid.ndim == 3:
        down, right = down[..., None], right[..., None]
    return ((grid[row, column] * (1 - right) + grid[row, column + 1] * right) * (1 - down)
            + (grid[row + 1, column] * (1 - right) + grid[row + 1, column + 1] * right) * down)


def blur(grid, amount):
    reach = int(3 * amount) + 1
    weights = np.exp(-.5 * (np.arange(-reach, reach + 1) / amount) ** 2)
    weights /= weights.sum()
    for axis in (0, 1):
        padded = np.pad(grid, [(reach, reach) if side == axis else (0, 0) for side in (0, 1)], mode="edge")
        grid = sum(weight * np.take(padded, np.arange(shift, shift + grid.shape[axis]), axis=axis)
                   for shift, weight in enumerate(weights))
    return grid.astype("f4")


def shade(heights, cell, lowest, highest, colors):
    """Colors from low ground to high, lit from three sides. Slopes are not exaggerated."""
    south, east = np.gradient(heights, cell)
    up = 1 / np.sqrt(east ** 2 + south ** 2 + 1)
    facing_east, facing_north = -east * up, south * up

    def lit(direction, angle):
        direction, angle = np.radians([direction, angle])
        return np.clip(facing_east * np.sin(direction) * np.cos(angle)
                       + facing_north * np.cos(direction) * np.cos(angle) + up * np.sin(angle), 0, 1)

    light = .6 * lit(315, 42) + .25 * lit(270, 50) + .15 * lit(0, 55)
    part = np.clip((heights - lowest) / (highest - lowest), 0, 1)[..., None]
    low, high = (np.array(color, float) for color in colors)
    picture = (low * (1 - part) + high * part) * (.28 + 1.05 * light[..., None])
    shadow = np.clip(.62 - light, 0, 1)[..., None] * .55
    return np.clip(picture * (1 - shadow) + np.array([18, 28, 44.]) * shadow, 0, 255).astype("f4")


def fetch(middle, size, project, zone):
    """Download the ground around a place, given in the meters of a UTM zone."""
    from rasterio.warp import transform_bounds

    crs = f"EPSG:{26900 + zone}"
    (x, y), (width, height) = middle, size
    near = (round(x - width / 2), round(y - height / 2), round(x - width / 2) + width, round(y - height / 2) + height)
    # A background height belongs to the northwest corner of its cell, so shift by half a cell.
    half = FAR_CELL / 2
    x, y = (near[0] + near[2]) / 2 - half, (near[1] + near[3]) / 2 + half
    far = (x - FAR_REACH, y - FAR_REACH, x + FAR_REACH, y + FAR_REACH)
    return Ground(read_heights(lidar_urls(project, zone, near), near, 1, crs),
                  read_heights(background_urls(transform_bounds(crs, "EPSG:4326", *far)), far, FAR_CELL, crs),
                  (near[0], near[3]))


def lidar_urls(project, zone, bounds):
    """USGS 1 m files are 10 km squares, named by their northwest corner."""
    west, south, east, north = (int(value // 10000) for value in bounds)
    return [f"{USGS}/1m/Projects/{project}/TIFF/USGS_1M_{zone}_x{x}y{y}_{project}.tif"
            for x in range(west, east + 1) for y in range(south + 1, north + 2)]


def background_urls(bounds):
    """USGS 10 m files are one degree squares, named by their northwest corner."""
    west, south, east, north = (math.floor(value) for value in bounds)
    names = [f"n{y + 1:02d}w{-x:03d}" for y in range(south, north + 1) for x in range(west, east + 1)]
    return [f"{USGS}/13/TIFF/current/{name}/USGS_13_{name}.tif" for name in names]


def read_heights(files, bounds, cell, crs, resampling="bilinear"):
    """Heights for an area, joined from every file that covers part of it. Only that part is read."""
    west, south, east, north = bounds
    shape = (round((north - south) / cell), round((east - west) / cell))
    heights = np.full(shape, np.nan, "f4")
    with ThreadPoolExecutor(4) as pool:
        for part in pool.map(lambda name: read_part(name, (west, north), shape, cell, crs, resampling), files):
            heights = np.where(np.isnan(heights), part, heights)
    missing = np.isnan(heights).mean()
    if missing:
        raise MapError(f"{missing:.1%} of the area has no heights")
    return heights


def read_part(name, corner, shape, cell, crs, resampling):
    """What one file has for the area. Heights it does not have are NaN."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT

    try:
        # Without this, opening a file also looks for others beside it, which is slow over the web.
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(name) as file, WarpedVRT(
                file, crs=crs, transform=from_origin(*corner, cell, cell), height=shape[0], width=shape[1],
                resampling=Resampling[resampling], nodata=-9999, dtype="float32") as part:
            values = part.read(1)
    except rasterio.errors.RasterioError as error:
        raise MapError(f"cannot read {name}: {error}") from error
    values[values < -1000] = np.nan
    return values
