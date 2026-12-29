"""Load the raw files into a Delta table. COPY INTO remembers which files it has seen,
so running this twice adds nothing twice."""

import shutil
import sys
from pathlib import Path

from pyspark.sql import SparkSession


def main(catalog: str, folder: str):
    spark = SparkSession.builder.getOrCreate()
    spark.sql(f"create schema if not exists {catalog}.power_raw")
    spark.sql(f"create volume if not exists {catalog}.power_raw.landing")
    landing = Path(f"/Volumes/{catalog}/power_raw/landing")
    for file in sorted(Path(folder).glob("*.parquet")):
        if not (landing / file.name).exists():
            shutil.copyfile(file, landing / file.name)
            print("copied", file.name)
    table = f"{catalog}.power_raw.observations"
    spark.sql(
        f"""create table if not exists {table} (
              source string, series string, ts_utc timestamp, value double,
              seen_at timestamp, run_id string)"""
    )
    spark.sql(
        f"""copy into {table} from (
              select source, series, cast(ts_utc as timestamp) as ts_utc, value,
                     cast(seen_at as timestamp) as seen_at, run_id
              from '{landing}')
            fileformat = parquet"""
    ).show()
    print(table, "has", spark.table(table).count(), "rows")


if __name__ == "__main__":
    main(*sys.argv[1:3])
