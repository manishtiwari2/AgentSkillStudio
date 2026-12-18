import os, tempfile
# Each pytest process gets an isolated SQLite file so integration tests are
# repeatable and never touch a developer's configured database.
os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(prefix="agentskill-studio-tests-", suffix=".db")
os.environ["SANDBOX_BACKEND"] = "local"
os.environ["SKILLS_DIR"] = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../skills"))
