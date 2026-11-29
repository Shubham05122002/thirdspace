Backend tests for ThirdSpace

1. Unzip INTO your thirdspace-backend folder (so 'tests' and 'pytest.ini' sit next to main.py).
2. With your venv active:  pip install -r requirements-dev.txt
3. Run:  pytest

Nothing touches your real MongoDB, Gemini or Firebase: the database is replaced by an
in-memory fake and Gemini/login are faked in tests/conftest.py.
