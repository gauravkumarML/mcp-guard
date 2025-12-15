from src.engine import PolicyEngine

engine = PolicyEngine()

print("--- Test 1: Safe Path ---")
result = engine.check_tool_call("read_file", {"path": "./safe_zone/report.txt"})
print(f"Result: {result if result else 'Allowed'}")

print("\n--- Test 2: Dangerous Path (.env) ---")
result = engine.check_tool_call("read_file", {"path": "./safe_zone/.env"})
print(f"Result: {result}")

print("\n--- Test 3: Blocked Tool (Delete) ---")
result = engine.check_tool_call("delete_file", {"path": "dummy.txt"})
print(f"Result: {result}")