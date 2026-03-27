"""PyInstaller entry point for Cesio-138 backend."""
import sys
sys.argv.append("--ipc")
from backend.main import main
main()
