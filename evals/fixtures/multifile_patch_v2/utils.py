def parse_csv(path):
    """Read a CSV file at the given path; return a list of rows."""
    with open(path, encoding="utf-8") as fh:
        return [line.strip().split(",") for line in fh if line.strip()]
