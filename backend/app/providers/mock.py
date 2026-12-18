"""Deterministic mock provider for offline development and testing.

This provider exists so the full pipeline — execution, sandbox, benchmarks,
dashboard — works without paid API keys. It is **explicitly labeled** as a
mock everywhere its results are stored or displayed.

Behavior:
- For known benchmark task slugs it returns a correct solution when the run is
  skill-assisted and a deliberately naive solution for the baseline. This
  makes the baseline-vs-skill comparison measurable and reproducible offline.
- For any other task it returns a structured, deterministic response that
  echoes the task and the skill guidance it received.

It never calls a network. Token counts are estimated from text length.
"""

from __future__ import annotations

import time

from app.providers.base import ProviderAdapter, ProviderRequest, ProviderResponse, estimate_tokens

# Known benchmark solutions: task_slug -> (baseline_code, skill_assisted_code, filename)
_KNOWN_SOLUTIONS: dict[str, tuple[str, str, str]] = {
    "fix-off-by-one-pagination": (
        # Baseline: naive implementation with an off-by-one error.
        "def paginate(items, page, per_page):\n"
        "    start = page * per_page\n"
        "    end = start + per_page + 1\n"
        "    return items[start:end]\n",
        # Skill-assisted: follows the debugging skill's checklist.
        "def paginate(items, page, per_page):\n"
        "    if page < 1:\n"
        "        raise ValueError('page must be >= 1')\n"
        "    if per_page < 1:\n"
        "        raise ValueError('per_page must be >= 1')\n"
        "    start = (page - 1) * per_page\n"
        "    end = start + per_page\n"
        "    return items[start:end]\n",
        "solution.py",
    ),
    "sql-top-customers": (
        "SELECT customer_id, SUM(amount) AS total FROM orders GROUP BY customer_id ORDER BY total LIMIT 5;\n",
        "SELECT customer_id, SUM(amount) AS total\n"
        "FROM orders\n"
        "WHERE status = 'completed'\n"
        "GROUP BY customer_id\n"
        "HAVING SUM(amount) > 0\n"
        "ORDER BY total DESC\n"
        "LIMIT 5;\n",
        "query.sql",
    ),
    "write-unit-tests-calculator": (
        "def add(a, b):\n    return a + b\n",
        "def add(a, b):\n    return a + b\n\n\n"
        "def test_add_positive():\n    assert add(2, 3) == 5\n\n\n"
        "def test_add_negative():\n    assert add(-1, -1) == -2\n\n\n"
        "def test_add_zero():\n    assert add(0, 0) == 0\n",
        "calculator.py",
    ),
    "secure-password-check": (
        "def check_password(pw):\n    return len(pw) >= 4\n",
        "import re\n\n\n"
        "def check_password(pw):\n"
        "    if not isinstance(pw, str) or len(pw) < 12:\n"
        "        return False\n"
        "    if not re.search(r'[A-Z]', pw):\n"
        "        return False\n"
        "    if not re.search(r'[a-z]', pw):\n"
        "        return False\n"
        "    if not re.search(r'\\d', pw):\n"
        "        return False\n"
        "    if not re.search(r'[^A-Za-z0-9]', pw):\n"
        "        return False\n"
        "    return True\n",
        "password.py",
    ),
    "dockerize-python-app": (
        "FROM python\nCMD [\"python\", \"app.py\"]\n",
        "FROM python:3.13-slim\n"
        "WORKDIR /app\n"
        "COPY requirements.txt .\n"
        "RUN pip install --no-cache-dir -r requirements.txt\n"
        "COPY . .\n"
        "RUN useradd -m appuser && chown -R appuser /app\n"
        "USER appuser\n"
        "EXPOSE 8000\n"
        "CMD [\"python\", \"app.py\"]\n",
        "Dockerfile",
    ),
    "rest-api-todos": (
        "from flask import Flask\napp = Flask(__name__)\n"
        "@app.route('/todos')\ndef list_todos():\n    return '[]'\n",
        "from flask import Flask, jsonify, request\n\n"
        "app = Flask(__name__)\n"
        "_todos = []\n"
        "_next_id = 1\n\n\n"
        "@app.route('/todos', methods=['GET'])\n"
        "def list_todos():\n"
        "    return jsonify(_todos)\n\n\n"
        "@app.route('/todos', methods=['POST'])\n"
        "def create_todo():\n"
        "    global _next_id\n"
        "    data = request.get_json(force=True)\n"
        "    title = data.get('title')\n"
        "    if not title:\n"
        "        return jsonify({'error': 'title is required'}), 400\n"
        "    todo = {'id': _next_id, 'title': title, 'done': False}\n"
        "    _next_id += 1\n"
        "    _todos.append(todo)\n"
        "    return jsonify(todo), 201\n\n\n"
        "if __name__ == '__main__':\n"
        "    app.run(host='0.0.0.0', port=8000)\n",
        "app.py",
    ),
}


class MockProvider(ProviderAdapter):
    name = "mock"

    def default_model(self) -> str:
        return "mock-deterministic-1"

    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        started = time.perf_counter()
        model = request.model or self.default_model()

        if request.task_slug in _KNOWN_SOLUTIONS:
            baseline_code, assisted_code, filename = _KNOWN_SOLUTIONS[request.task_slug]
            code = assisted_code if request.skill_assisted else baseline_code
            text = f"```{self._lang(filename)}\n{code}```\n"
        else:
            text = self._generic_response(request)

        latency_ms = int((time.perf_counter() - started) * 1000)
        return ProviderResponse(
            text=text,
            model=model,
            input_tokens=estimate_tokens(request.prompt),
            output_tokens=estimate_tokens(text),
            estimated_cost_usd=0.0,
            latency_ms=max(latency_ms, 1),
            provider=self.name,
        )

    @staticmethod
    def _lang(filename: str) -> str:
        return {"solution.py": "python", "calculator.py": "python", "password.py": "python",
                "app.py": "python", "query.sql": "sql", "Dockerfile": "dockerfile"}.get(filename, "")

    @staticmethod
    def _generic_response(request: ProviderRequest) -> str:
        has_skill = "SKILL" in request.prompt
        return (
            "# Mock provider response (demonstration — no real LLM was called)\n\n"
            f"Task received: {request.prompt[:200].strip()}...\n\n"
            f"Skill guidance applied: {'yes' if has_skill else 'no'}\n\n"
            "## Plan\n"
            "1. Restate the goal and constraints.\n"
            "2. Identify edge cases and failure modes.\n"
            "3. Implement the smallest correct change.\n"
            "4. Verify with tests before finishing.\n\n"
            "## Output\n"
            "```python\n"
            "def solution():\n"
            "    \"\"\"Replace with a real provider for actual code generation.\"\"\"\n"
            "    return None\n"
            "```\n"
        )
