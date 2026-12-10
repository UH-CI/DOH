""" 
This script builds a local SQLite database (DOH_AMHD_NO_PII.db) by automatically 
importing every CSV file found in the data/ folder as its own table.

Step-by-Step Breakdown:
Finds all CSV files: Looks inside the data/ directory for any *.csv files, sorted 
alphabetically. If none are found, it stops with a FileNotFoundError.

Loads and cleans each CSV:
    Uses read_csv_safely() to read each file into a pandas DataFrame. If a file 
    has malformed rows that trigger a ParserError, it prints a warning and retries 
    while skipping the bad lines (on_bad_lines="skip").

    Normalizes all column names to lowercase and strips leading/trailing whitespace.

    Uses the filename without the .csv extension (csv_file.stem) as the table name.

Writes tables to SQLite:
    Opens (or creates) DOH_AMHD_NO_PII.db.

    Writes each DataFrame to a SQLite table using if_exists="replace" (overwriting 
    any existing table of the same name) and index=False (excluding the pandas row index).

    Prints a summary of row counts and closes the connection.

Verifies the schema: Reconnects to the database, runs PRAGMA table_info(...) on each 
created table, and prints out the resulting column names to confirm everything loaded properly.

Commented-out helper: The final commented line is a standalone terminal one-liner to 
inspect the columns of a specific table (discharge_data_view_demographics) without running the full script.

Notable Caveats

Destructive reload: if_exists="replace" drops and recreates each table every time the script runs.

Type inference: Unlike your MSSQL import script that forces dtype=str, pd.read_csv() here 
lets pandas guess column types—so leading zeros (like ZIP codes or undelimited dates) 
may be parsed as integers.
 """
import pandas as pd
import sqlite3
from pathlib import Path
from pandas.errors import ParserError
from clear_cache import clear_cache

# Database name
DB_NAME = "DOH_AMHD_NO_PII.db"
DATA_DIR = Path("data")


def read_csv_safely(csv_path: Path) -> pd.DataFrame:
    """
    Read a CSV file with a fallback for malformed rows.

    Most files load normally. A few legacy exports may contain a bad line,
    so we retry with `on_bad_lines='skip'` when needed.
    """
    try:
        return pd.read_csv(csv_path)
    except ParserError:
        print(f"Warning: parser issue in '{csv_path.name}', retrying with bad-line skipping.")
        return pd.read_csv(csv_path, on_bad_lines="skip")

# Load all CSVs from the data directory
print("Loading CSV files...")
csv_files = sorted(DATA_DIR.glob("*.csv"))
if not csv_files:
    raise FileNotFoundError(f"No CSV files found in {DATA_DIR.resolve()}")

tables: dict[str, pd.DataFrame] = {}
for csv_file in csv_files:
    table_name = csv_file.stem
    df = read_csv_safely(csv_file)
    df.columns = df.columns.str.lower().str.strip()
    tables[table_name] = df
    print(f"Loaded {len(df):,} rows from {csv_file.name} -> table '{table_name}'")
    print(f"{table_name} columns: {df.columns.tolist()}")

# Connect to SQLite (local development database)
print(f"\nConnecting to SQLite database ({DB_NAME})...")
conn = sqlite3.connect(DB_NAME)

try:
    # Save as tables - names match CSV filenames without extension.
    for table_name, df in tables.items():
        print(f"Creating '{table_name}' table...")
        df.to_sql(table_name, conn, if_exists="replace", index=False)

    print(f"\n✅ Database tables created successfully in {DB_NAME}")
    for table_name, df in tables.items():
        print(f"  - {table_name}: {len(df):,} rows")

finally:
    conn.close()

# Verify table structure
print("\nVerifying table structure...")
conn = sqlite3.connect(DB_NAME)
cursor = conn.cursor()

for table in tables:
    cursor.execute(f"PRAGMA table_info({table})")
    print(f"\n{table} columns:")
    for row in cursor.fetchall():
        print(f"  - {row[1]}")

# Add indexes so joins match MSSQL performance
print("Creating indexes...")
conn.execute("CREATE INDEX IF NOT EXISTS idx_discharges_diag_record_id_dx ON adad_discharges_diagnosis (record_id, diagnosis)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_discharges_demo_record_id ON adad_discharges_demographics (record_id)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_discharges_demo_su_record_id ON adad_discharges_demographics (is_su_only, record_id)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_sudors_demo_person_id ON adad_sudors_demographics (person_id)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_sudors_diag_person_dx ON adad_sudors_diagnosis (person_id, diagnosis)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_dose_diag_record_dx ON adad_dose_diagnosis (record_id, diagnosis)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_dose_demo_record_id ON adad_dose_demographics (record_id)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_adad_service_view_client_id ON adad_service_view_test (client_id)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_adad_indicators_view_client_id ON adad_indicators_view (client_id)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_adad_indicators_view_client_id ON adad_indicators_view (client_id)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_amhd_crisis_stabilization_bed_patid ON amhd_crisis_stabilization_bed (patid)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_amhd_dates_of_service_patid ON amhd_dates_of_service (patid, date_of_service)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_amhd_dashboard_fact_patid ON amhd_dashboard_fact (patid)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_camhd_co_mh_su_view_client_id ON camhd_co_mh_su_view (client_id)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_amhd_mh_services_view_patid ON amhd_mh_services_view (patid)")
conn.commit()

conn.close()

print("Clearing cache") 
clear_cache() # empty the cache directory

# python -c "import sqlite3; conn = sqlite3.connect('DOH_AMHD_NO_PII.db'); cursor = conn.cursor(); cursor.execute('PRAGMA table_info(discharge_data_view_demographics)'); print('discharge_data_view_demographics columns:'); [print(f\"  {row[1]}\") for row in cursor.fetchall()]; conn.close()"