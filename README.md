# BuscaEmprego — Radar de Editais, Terceirizadas & Vagas

Aplicação web em FastAPI para buscar oportunidades de emprego em **concursos públicos / PSS**, **licitações de terceirização (PNCP)**, **portais CLT (InfoJobs, Catho)**, **canais públicos do Telegram** e **buscas avançadas na Web/PDF/WhatsApp**, com expansão automática de nomenclaturas neutras.

## Como executar localmente

1. Pelo atalho no Windows: dê um duplo clique em `iniciar.bat`.
2. Ou via terminal:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Acesse no navegador: `http://127.0.0.1:8000`

## Como rodar pelo GitHub

- **GitHub Pages + GitHub Actions (painel automático):**
  O workflow `.github/workflows/pages.yml` coleta as vagas diariamente às 08h (ou sob demanda em *Actions → Run workflow*) e publica o site estático com `dist/data/latest.json`. Basta ativar **Settings → Pages → Source: GitHub Actions** no repositório.
- **GitHub Codespaces (busca em tempo real no navegador):**
  Abra **Code → Codespaces → Create codespace on main**. O `.devcontainer/devcontainer.json` instala as dependências e inicia o servidor na porta `8000`.
