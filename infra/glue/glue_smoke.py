"""Two-minute check that Glue can read one file from the bucket and write one back."""

import sys

from awsglue.utils import getResolvedOptions
from pyspark.sql import SparkSession

bucket = getResolvedOptions(sys.argv, ["bucket"])["bucket"]
spark = SparkSession.builder.config("spark.sql.session.timeZone", "UTC").getOrCreate()
df = spark.read.parquet(f"s3://{bucket}/raw/bronze/date=2025-10-01/part-0.parquet")
spark.createDataFrame([(df.count(),)], ["rows"]).coalesce(1).write.mode("overwrite").csv(f"s3://{bucket}/smoke/")
