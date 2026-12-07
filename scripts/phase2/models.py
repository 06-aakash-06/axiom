"""Run optional, locally installed models; retain prompts, responses and timings."""
from src.discovery.model import collect

if __name__ == "__main__":
    collect()
