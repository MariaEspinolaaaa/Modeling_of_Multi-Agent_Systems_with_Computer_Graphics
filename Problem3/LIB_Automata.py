import numpy, mesa
import imageio.v2 as imageio
from matplotlib import pyplot
from statistics import NormalDist


class ANDCell(mesa.Agent):
    def __init__(self, model, row, col):
        super().__init__(model)
        self.row = row
        self.col = col
        self.state = 0

class ANDAutomaton(mesa.Model):
    def __init__(self, size=20, Density=0.5, Seed=None):
        super().__init__()
        self.size = size
        self.Density = Density
        self.grid = numpy.zeros((size, size), dtype=numpy.uint8)

        self.cells = [
            [ANDCell(self, r, c) for c in range(size)]
            for r in range(size)
        ]

        # Seed (first row): 1 x size array from a normal distribution.
        # A cell is 1 when its value is above the threshold that leaves `Density` of the cells on;
        # with Density = 0.5 the threshold is 0 (half of a normal distribution is positive).
        rng = numpy.random.default_rng(Seed)
        threshold = NormalDist().inv_cdf(1 - Density)
        y = rng.standard_normal(size) > threshold
        self.grid[0, :] = y.astype(numpy.uint8)

        for c in range(size):
            self.cells[0][c].state = int(self.grid[0, c])
        self.step_count = 0

    def new_kernel(self, x, y, z):
        # AND of the left (x) and right (z) neighbours
        match f"{x}{y}{z}":
            case "111":
                return 1
            case "110":
                return 0
            case "101":
                return 1
            case "100":
                return 0
            case "011":
                return 0
            case "010":
                return 0
            case "001":
                return 0
            case "000":
                return 0

    def step(self):
        r = self.step_count + 1
        if r >= self.size:
            self.running = False
            return

        previous = self.grid[r - 1]
        new_row = numpy.zeros(self.size, dtype=numpy.uint8)

        for c in range(self.size):
            x = previous[c - 1] if c > 0 else 0
            y = previous[c]
            z = previous[c + 1] if c < self.size - 1 else 0
            new_row[c] = self.new_kernel(x, y, z)

        self.grid[r] = new_row

        for c in range(self.size):
            self.cells[r][c].state = int(new_row[c])

        self.step_count += 1

        if self.step_count >= self.size - 1:
            self.running = False

def Automata2GIFF(Options):

    GridSize = Options.GridSize;

    model = ANDAutomaton(size = GridSize, Density = Options.Density, Seed = Options.Seed);
    frames = []

    print("Seed (first row):", model.grid[0])

    # Initial frame plus one frame for each generated row.
    for _ in range(GridSize):
        fig, ax = pyplot.subplots(figsize=(6, 6))
        ax.imshow(model.grid, cmap="binary", interpolation="nearest", vmin=0, vmax=1)
        ax.set_title(f"AND Cellular Automaton — Step {model.step_count}")
        ax.set_xlabel("Column")
        ax.set_ylabel("Row")
        ax.set_xticks(numpy.arange(0, GridSize, 5))
        ax.set_yticks(numpy.arange(0, GridSize, 5))
        ax.grid(False)
        fig.tight_layout()

        fig.canvas.draw()
        frame = numpy.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()
        frames.append(frame)
        pyplot.close(fig)

        if model.running:
            model.step()

    imageio.mimsave(Options.File, frames, duration =1 / Options.FPS, loop=0)
    print(f"GIF saved as: {Options.File}")
