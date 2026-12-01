import LIB
import argparse
import datetime

def main():
	parser = argparse.ArgumentParser("Problem1", description = "Problem 1 for TC2008b");
	subparsers = parser.add_subparsers(dest = "cmd", required = True);

	subparser = subparsers.add_parser("Matrix",  description = "Generates the adjacency matrix of the graph");
	subparser.add_argument("--File", default = "Graph.csv", type = str, help = "CSV file with the edges (From, To, Probability)");
	subparser.set_defaults(func = LIB.Matrix);

	subparser = subparsers.add_parser("Paths",  description = "Generates random paths and computes their likelihood");
	subparser.add_argument("--File", default = "Graph.csv", type = str, help = "CSV file with the edges (From, To, Probability)");
	subparser.add_argument("--Paths", default = 4, type = int, help = "Number of random paths");
	subparser.add_argument("--Length", default = 6, type = int, help = "Number of states in each path");
	subparser.add_argument("--Start", default = None, type = str, help = "Start state (random if not given)");
	subparser.add_argument("--Seed", default = 1, type = int, help = "Random seed");
	subparser.set_defaults(func = LIB.Paths);

	Options = parser.parse_args();

	print(str(Options) + "\n");

	Options.func(Options);


if __name__ == "__main__":
	print("\n" + "\033[0;32m" + "[start] " + str(datetime.datetime.now()) + "\033[0m" + "\n");
	main();
	print("\n" + "\033[0;32m" + "[end] "+ str(datetime.datetime.now()) + "\033[0m" + "\n");
