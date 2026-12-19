def write_csv(rows, out):
    for row in rows:
        out.write(";".join(str(cell) for cell in row) + "\n")
