# Airflow 3 with the project's tools. The project's own packages go in a separate virtualenv (/opt/tk), so they
# can't clash with Airflow's pinned dependencies; Airflow's Python gets only duckdb, which the DAG's helpers use.
FROM apache/airflow:3.4.1-python3.12
USER root
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-21-jre-headless git \
    && rm -rf /var/lib/apt/lists/* && ln -s /usr/lib/jvm/java-21-openjdk-* /opt/java
ENV JAVA_HOME=/opt/java
RUN python -m venv /opt/tk && chown -R airflow: /opt/tk
USER airflow
RUN /opt/tk/bin/pip install --no-cache-dir "duckdb>=2,<3" "pyspark==4.1.*" "pandas>=2.2,<3" "numpy>=2,<2.5" \
    "pyarrow>=18" "h3>=4,<5" "matplotlib>=3.9,<4" "zstandard>=0.23" "dbt-core>=1.10,<2" "dbt-duckdb>=1.10,<2" \
    && pip install --no-cache-dir "duckdb>=2,<3"
