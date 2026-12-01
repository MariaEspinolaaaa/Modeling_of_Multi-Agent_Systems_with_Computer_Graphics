import numpy, pandas
from pathlib import Path

BASE = Path(__file__).resolve().parent


def load_graph(File):
    # Edges of the graph: From, To, Probability
    DF = pandas.read_csv(BASE / File);
    States = sorted(set(DF["From"]) | set(DF["To"]));
    return DF, States

def adjacency_matrix(DF, States):
    A = numpy.zeros((len(States), len(States)), dtype = numpy.float64);

    for _, row in DF.iterrows():
        i = States.index(row["From"]);
        j = States.index(row["To"]);
        A[i, j] = row["Probability"];

    return A

def random_path(A, States, start, length, rng):
    # Walk the chain: the next state is drawn with the probabilities of the current row
    path = [start];
    for _ in range(length - 1):
        i = States.index(path[-1]);
        j = rng.choice(len(States), p = A[i, :]);
        path.append(States[j]);
    return path

def likelihood(A, States, path):
    # P(path) = product of the transition probabilities along the path
    p = 1.0;
    for a, b in zip(path, path[1:]):
        p *= A[States.index(a), States.index(b)];
    return p


def Matrix(Options):  # python Main.py Matrix --File Graph.csv
    DF, States = load_graph(Options.File);
    A = adjacency_matrix(DF, States);

    Matrix = pandas.DataFrame(A, index = States, columns = States);
    print("Adjacency matrix (row = from, column = to):\n");
    print(Matrix);
    print("\nRow sums:", A.sum(axis = 1));

    Matrix.to_csv(BASE / "AdjacencyMatrix.csv");
    print("\nSaved: AdjacencyMatrix.csv");

def Paths(Options):  # python Main.py Paths --File Graph.csv --Paths 4 --Length 6 --Start S0
    DF, States = load_graph(Options.File);
    A = adjacency_matrix(DF, States);
    rng = numpy.random.default_rng(Options.Seed);

    rows = [];
    for k in range(Options.Paths):
        start = Options.Start if Options.Start else States[rng.integers(len(States))];
        path = random_path(A, States, start, Options.Length, rng);
        p = likelihood(A, States, path);
        steps = " x ".join(f"{A[States.index(a), States.index(b)]:g}" for a, b in zip(path, path[1:]));
        rows.append({"Path": k + 1,
                     "States": " -> ".join(path),
                     "Transitions": steps,
                     "Likelihood": p,
                     "LogLikelihood": numpy.log(p)});

    Result = pandas.DataFrame(rows);
    pandas.set_option("display.max_colwidth", None);
    print(Result.to_string(index = False));

    Result.to_csv(BASE / "Paths.csv", index = False);
    print("\nSaved: Paths.csv");
