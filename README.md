# BuscaEmprego — Radar de Editais, Terceirizadas & Vagas

Aplicação web local em FastAPI para buscar oportunidades de emprego em **concursos públicos / PSS**, **licitações de terceirização (PNCP)**, **portais CLT (InfoJobs, Catho)**, **canais públicos do Telegram** e **buscas avançadas na Web/PDF/WhatsApp**, com expansão automática de nomenclaturas neutras.

## Como executar

1. Pelo atalho no Windows: dê um duplo clique em `iniciar.bat`.
2. Ou via terminal:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Acesse no navegador: `http://127.0.0.1:8000`
