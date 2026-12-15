
from dotenv import load_dotenv
from supabase import create_client
import os

load_dotenv()

url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")

print("Checking Supabase configuration...")

if not url or not key:
    print("ERROR: URL or API key missing in .env")
    raise SystemExit

print("Project URL:", url)
print("API key found:", bool(key))

try:
    supabase = create_client(url, key)

    print("\nTesting students table...")

    result = (
        supabase
        .table("students")
        .select("id")
        .limit(1)
        .execute()
    )

    print("SUCCESS: Supabase connection works!")
    print("Query completed successfully.")
    print("Rows returned:", len(result.data))

except Exception as e:
    print("\nCONNECTION FAILED")
    print("Error type:", type(e).__name__)
    print("Error:", str(e))
