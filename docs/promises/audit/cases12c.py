def e(key, promise, path, old, new, tests):
    return (key, promise, tests, [(path, old, new)])
def sh(key, promise, tests, cmd):
    return (key, promise, tests, cmd)
T = "tests/dash/test_12_promises.py"
CASES = [
 e("doctor_db_schema", "doctor.py checks the database's schema version", "scripts/doctor.py",
   "got == contract.SCHEMA_VERSION)", "True)", T),
 e("doctor_models", "doctor.py checks Ollama's models in sim mode", "scripts/doctor.py",
   'check(f"ollama has {tag}", tag in have or f"{tag}:latest" in have)', 'check(f"ollama has {tag}", True)', T),
]
