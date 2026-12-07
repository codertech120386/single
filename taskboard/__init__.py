"""taskboard: a small task-tracker JSON API, built to give Fleet CI a real test suite to run.

Layers, each tested on its own:
  models  - what a task is, and the validation of what a client sends
  store   - SQLite persistence (filters, pagination, updates)
  service - the business rules (completing, reopening, overdue, stats) over a store and a clock
  api     - the HTTP surface (routing, JSON, status codes)

Standard library only at run time.
"""

__version__ = "1.0.0"
