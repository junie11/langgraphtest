from utils import parse_csv


def main(rows):
    return parse_csv(rows)


print(len(main(["a,b", "c,d"])))
