# Runs the evaluation anywhere Docker runs. No API key is baked in.
#
#   docker build -t llm-two-pass-eval .
#   docker run --rm llm-two-pass-eval --mock                      # offline, no key, no cost
#   docker run --rm -e GEMINI_API_KEY=your_key \
#     -v "$(pwd)/results:/app/results" llm-two-pass-eval          # real run, results saved to your folder
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY data/ data/
COPY tests/ tests/
COPY results/ results/

RUN useradd --create-home evaluser && chown -R evaluser /app
USER evaluser

ENTRYPOINT ["python", "src/run_eval.py"]
CMD ["--mock"]
