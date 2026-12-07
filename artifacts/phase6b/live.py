import json
from src.axiom.factual import Session, run
from src.axiom.registry import Registry, DEFAULT

session = Session()
questions = [
    "What was onion inflation in Tamil Nadu in October 2026?",
    "How has it changed since September?",
    "What about Kerala?",
    "What was the onion CPI index instead?",
    "What about brinjal?",
    "What was aubergine inflation in Kerala Urban in October 2026?",
    "What was onion inflation in Atlantis in October 2026?",
]
for question in questions:
    result = run(question, Registry(DEFAULT), session=session)
    print(json.dumps({"question": question, **result}), flush=True)
