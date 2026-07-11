param(
  [int]$Port = 8000,
  [string]$HostName = "127.0.0.1"
)

if (-not (Test-Path .\.venv\Scripts\python.exe)) {
  python -m venv .venv
}

& .\.venv\Scripts\python -m pip install -r requirements.txt
& .\.venv\Scripts\python -m uvicorn backend.main:app --host $HostName --port $Port
