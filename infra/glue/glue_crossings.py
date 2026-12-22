"""AWS Glue entry point: the same crossing job as the laptop, reading and writing S3.

Arguments: --bucket, --start, --end, --zones (comma-separated), --include_rule_on (true/false),
--variant (main or wide_gap). The tenknots package comes in through --extra-py-files, and
crossings.sql and zones.csv through --extra-files.
"""

import datetime as dt
import os
import sys

from awsglue.utils import getResolvedOptions

args = getResolvedOptions(sys.argv, ["bucket", "start", "end", "zones", "include_rule_on", "variant"])
os.environ.setdefault("TENKNOTS_SQL", "crossings.sql")
os.environ.setdefault("TENKNOTS_ZONES", "zones.csv")
os.environ.setdefault("SPARK_MASTER", "cluster")

from tenknots import crossings  # noqa: E402

bucket = args["bucket"]
start, end = dt.date.fromisoformat(args["start"]), dt.date.fromisoformat(args["end"])
zones = [z for z in args["zones"].split(",") if z]
days = [start - dt.timedelta(days=1) + dt.timedelta(days=i) for i in range((end - start).days + 3)]
paths = [f"s3://{bucket}/raw/bronze/date={d}/part-0.parquet" for d in days]

spark = crossings.spark_session("ten-knots-glue")
spark.conf.set("spark.sql.files.ignoreMissingFiles", "true")
include = args["include_rule_on"].lower() == "true"
fct, histogram, profile = crossings.build(spark, None, start, end, zones, include, args["variant"], paths=paths)
out = f"s3://{bucket}/silver" + ("" if args["variant"] == "main" else f"_{args['variant']}")
for name, df in [("fct_zone_crossing", fct), ("speed_histogram", histogram), ("speed_profile", profile)]:
    df.write.mode("overwrite").partitionBy("zone_id").parquet(f"{out}/{name}")
print(f"wrote {spark.read.parquet(out + '/fct_zone_crossing').count()} crossings to {out}")
