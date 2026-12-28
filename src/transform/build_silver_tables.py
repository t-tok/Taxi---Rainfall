from pathlib import Path
import duckdb
import logging

logger = logging.getLogger(__name__)

folder = Path("src/transform/sql/silver")
out_dir_str = "data/silver"
out_dir = Path(out_dir_str)
to_partition = ["rainfall_readings", "taxi_positions", "taxi_totals"]

def main() -> None:
    failed_tbls = []
    out_dir.mkdir(parents=True, exist_ok=True)
    for file_path in sorted(folder.glob("*.sql")):
        q = file_path.read_text(encoding="utf-8")
        tbl_name = file_path.stem
        if tbl_name in to_partition:
            parentheses = "FORMAT parquet, PARTITION_BY (observed_date), OVERWRITE"
            out_str = f"{out_dir_str}/{tbl_name}"
            row_count_str = f"read_parquet('{out_str}/**/*.parquet', hive_partitioning=true)"
        else:
            parentheses = "FORMAT parquet"
            out_str = f"{out_dir_str}/{tbl_name}.parquet"
            row_count_str = f"'{out_str}'"
        try:
            duckdb.sql(f"""
                COPY ({q}) TO '{out_str}' ({parentheses})
            """)
            row_count = duckdb.sql(f"""
                SELECT COUNT(*) FROM {row_count_str}
            """).fetchall()[0][0]
            logger.info("saved %s rows of %s -> %s", row_count, tbl_name, out_str)
        except duckdb.Error:
            failed_tbls.append(tbl_name)
            logger.exception("%s table query failed", tbl_name)

    if failed_tbls:
        raise RuntimeError(f"Failed tables: {failed_tbls}")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format = "%(asctime)s %(levelname)s %(message)s")
    main()