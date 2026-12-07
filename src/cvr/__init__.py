"""Clinic Voice Receptionist: a voice AI receptionist for a (fictional) Polish clinic network."""

from pathlib import Path

__version__ = "1.0.0"

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
WORLD_DIR = DATA_DIR / "world"
SCENARIO_DIR = DATA_DIR / "scenarios"
AUDIO_DIR = DATA_DIR / "audio"
CONFIG_DIR = ROOT / "config"
RESULTS_DIR = ROOT / "results"
SITE_DIR = ROOT / "site"
WORK_DIR = ROOT / "work"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
