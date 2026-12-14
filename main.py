#!/usr/bin/env python3
"""Convenience entry shim to run THERM directly from the repository root."""

from therm.main import main

if __name__ == "__main__":
    raise SystemExit(main())
