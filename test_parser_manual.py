from parser import parse_subject, SubjectParseError

subjects = [
    "[WG-1234][Design] Pump station review",
    "[INT-001][Admin] Weekly meeting",
    "[WG-9999]Site]",
    "Weekly team meeting",
    "[WG-1234][Draftsperson]",
]

for s in subjects:
    print(f"\nTesting: {s}")
    try:
        result = parse_subject(s)
        print("Parsed OK:", result)
    except SubjectParseError as e:
        print("Parse failed:", e)
