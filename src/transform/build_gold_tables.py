from pathlib import Path
import duckdb
import logging

logger = logging.getLogger(__name__)

folder = Path("src/transform/sql/gold")
out_dir_str = "data/gold"
out_dir = Path(out_dir_str)
ordered_tables = ['dim_planning_areas', 'int_areas_stations', 'int_areas_rainfall_intervals']

def main() -> None:
    duckdb.sql("LOAD spatial")
    failed_tbls = []
    out_dir.mkdir(parents=True, exist_ok=True)
    for tbl_name in ordered_tables:
        file_path = folder / f'{tbl_name}.sql'
        q = file_path.read_text(encoding="utf-8")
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