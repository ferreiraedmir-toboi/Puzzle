# 🧩 Puzzle Diário — Sudoku & Palavras Cruzadas (PT-BR)

PWA **mobile-first** em português do Brasil, otimizado para **iPhone (Safari / iOS 16.4+)**, com **Sudoku 9×9** e **Palavras Cruzadas PT-BR** novos todos os dias, **100% jogável sem internet** e aviso diário às **06:30 (America/Sao_Paulo)**.

Arquitetura **100% estática** (sem backend, sem login): **Python 3.11+ + GitHub Actions + GitHub Pages + PWA Offline-First**.

---

## Estrutura do Projeto

```text
puzzle-diario/
├── .github/workflows/
│   ├── daily-generate.yml   # 05:30 BRT (08:30 UTC): gera 7 dias, testa e publica no Pages
│   └── daily-notify.yml     # 06:30 BRT (09:30 UTC): envia Web Push + fallback Telegram/E-mail
├── app/                     # PWA leve (Vanilla JS ES Modules + CSS + Service Worker)
│   ├── index.html           # Meta tags iOS, safe-areas, onboarding Safari
│   ├── manifest.json        # display: standalone
│   ├── sw.js                # Pré-cache shell, prefetch 7 dias, Push e notificationclick
│   ├── css/styles.css       # Dark/light automático, alvos >= 44px, fonte >= 16px
│   ├── icons/               # apple-touch-icon (180x180), 192x192, 512x512, SVG
│   └── js/                  # main, storage (IndexedDB), sync, sudoku-ui, crossword-ui, push
├── data/
│   ├── config.json          # Data de início, horário, dificuldade e VAPID público
│   ├── index.json           # Índice com próximos 7 dias + histórico de 14 dias
│   ├── history_hashes.json  # Hashes de todos os puzzles criados (nunca repete)
│   ├── notify_log.json      # Registro real do horário de disparo às 06:30 BRT
│   ├── AAAA-MM-DD.json      # Pacote diário (Sudoku + Cruzadas)
│   └── examples/            # Exemplos salvos: semana-01.json e semana-10.json
├── generator/               # Gerador Python 3.11+ (stdlib puro para geração)
├── scripts/                 # build_site.py e generate_vapid.py
└── tests/                   # Testes automatizados (Python unittest + Node SW test)
```

---

## Publicação no GitHub Pages (Guia de 1 Minuto)

1. Crie um repositório público (ou privado com Pages habilitado) no GitHub chamado **`puzzle-diario`**.
2. Conecte e envie este repositório local:
   ```bash
   git remote add origin https://github.com/SEU_USUARIO/puzzle-diario.git
   git branch -M main
   git push -u origin main
   ```
3. No GitHub, abra **Settings → Pages → Build and deployment → Source** e selecione **GitHub Actions**.
4. Aguarde ~1 minuto o workflow **Gerar Puzzles Diários e Publicar Pages** concluir.
5. Seu link HTTPS ficará no ar em:
   **`https://SEU_USUARIO.github.io/puzzle-diario/`**

---

## Passo a Passo no iPhone (Safari / iOS 16.4+)

### 1. Instalar o app pelo Safari
1. Abra o link HTTPS do GitHub Pages **no Safari** do iPhone (não funciona dentro de Chrome ou WebView).
2. No primeiro acesso, o app exibirá a tela de onboarding com o guia visual.
3. Toque no botão **Compartilhar** (quadrado com seta para cima na barra inferior do Safari).
4. Role para baixo e toque em **Adicionar à Tela de Início** → **Adicionar**.
5. Feche o Safari e passe a abrir o **Puzzle Diário** sempre pelo ícone na Tela de Início.

### 2. Ativar as notificações às 06:30 e ajustar o Modo de Foco
1. Gere suas chaves VAPID uma única vez:
   ```bash
   pip install -r generator/requirements.txt
   python3 scripts/generate_vapid.py
   ```
2. No GitHub (**Settings → Secrets and variables → Actions**), adicione os Secrets:
   - `VAPID_PUBLIC_KEY` (também pode colocar em `data/config.json` → `push.vapid_public_key`)
   - `VAPID_PRIVATE_KEY`
   - `VAPID_SUBJECT` (ex.: `mailto:voce@exemplo.com`)
   - `APP_URL` (ex.: `https://SEU_USUARIO.github.io/puzzle-diario/`)
3. Após o workflow atualizar o Pages, abra o app **pelo ícone da Tela de Início** no iPhone, toque na aba **06:30** e toque em **Ativar avisos às 06:30** → **Permitir**.
4. Toque em **Copiar assinatura JSON** e cole o conteúdo no Secret **`PUSH_SUBSCRIPTIONS_JSON`** do GitHub (você pode usar um objeto JSON único ou uma lista `[ {...}, {...} ]` para vários iPhones).
5. **Ajuste o Modo de Foco / Não Perturbe (importante no iPhone):**
   - Vá em **Ajustes → Foco → Sono** (ou **Não Perturbe**).
   - Toque em **Apps → Permitir Notificações de → Adicionar Apps**.
   - Selecione **Puzzle Diário** para o aviso das 06:30 não ser silenciado.

### 3. Configurar o Fallback (Telegram Bot e/ou E-mail)
Se o Web Push falhar (ou se a assinatura expirar), o workflow dispara automaticamente os canais configurados nos GitHub Secrets:

- **Telegram Bot (ótimo no iPhone):**
  1. Fale com `@BotFather` no Telegram → `/newbot` → copie o token em `TELEGRAM_BOT_TOKEN`.
  2. Envie `/start` para o seu bot e pegue seu `chat_id` (ex.: via `https://api.telegram.org/bot<TOKEN>/getUpdates`) → salve em `TELEGRAM_CHAT_ID`.
- **E-mail (SMTP):**
  - `SMTP_HOST` (ex.: `smtp.gmail.com`), `SMTP_PORT` (`587` ou `465`), `SMTP_USER`, `SMTP_PASSWORD` (Senha de App no Gmail), `ALERT_EMAIL_TO`.

> **Dica:** Para receber Telegram/E-mail *além* do Web Push, rode o workflow `daily-notify.yml` com `always_fallback=true` ou adicione `--always-fallback` ao comando no workflow.

### 4. Testar o Modo Avião (100% Offline)
1. Abra o **Puzzle Diário** instalado no iPhone com internet ligada.
2. Verifique no topo o indicador verde **`Online • atualizado em HH:MM`** e na aba **Dias** confirme **7 dias offline**.
3. Ative o **Modo Avião** (desligue Wi-Fi e 4G/5G).
4. Feche completamente o app (arraste para cima no seletor de apps) e abra-o novamente.
5. O app abrirá normalmente exibindo **`Offline • atualizado em HH:MM`**, permitindo jogar Sudoku e Cruzadas do dia e dos próximos 6 dias, salvando progresso, streak e tempo no IndexedDB.

### 5. Alterar Horário e Dificuldade
- **Horário de geração e aviso:**
  - Edite os `cron` em `.github/workflows/daily-generate.yml` (`30 8 * * *` = 05:30 BRT) e `.github/workflows/daily-notify.yml` (`30 9 * * *` = 06:30 BRT).
  - Atualize `notify_time_brt` e `generate_time_brt` em `data/config.json`.
- **Dificuldade e data de início:**
  - Edite `data/config.json`:
    - `start_date`: data da Semana 1 (`AAAA-MM-DD`).
    - `difficulty.weekly_growth_rate`: `0.05` (+5% por semana).
    - `difficulty.max_week_cap`: `26` (teto máximo) e `max_level`: `10`.
    - `difficulty.sudoku_base_clues`: `40`, `sudoku_clue_decay`: `0.95`, `sudoku_min_clues`: `24`.

---

## Fórmula da Dificuldade Progressiva (+5% por Semana)

Definida em [`generator/difficulty.py`](generator/difficulty.py) e exibida no app como **`Semana N • Nível X`**:

- $\text{semana} = \max\left(1,\ \lfloor (\text{hoje} - \text{início}) / 7 \rfloor + 1\right)$
- $\text{semana\_efetiva} = \min(\text{semana},\ 26)$ *(teto máximo: Semana 26 / Nível 10)*
- $\text{fator} = 1{,}05^{(\text{semana\_efetiva} - 1)}$ *(vai de `1.0000x` na Semana 1 até `3.3864x` no teto)*
- **Sudoku:**
  - $\text{pistas} = \max\left(24,\ \operatorname{round}\left(40 \times 0{,}95^{(\text{semana\_efetiva} - 1)}\right)\right)$
  - Técnica lógica mínima exigida:
    - Semanas 1–3: `Hidden Single`
    - Semanas 4–6: `Pointing Pair`
    - Semanas 7–12: `Naked Pair` (Par descoberto)
    - Semanas 13–26: `X-Wing` ou superior
- **Palavras Cruzadas (PT-BR):**
  - Combina 4 eixos em função do fator semanal:
    1. **Grade:** `7×7` (Sem 1–3) → `8×8` (Sem 4–6) → `9×9` (Sem 7–11) → `10×10` (Sem 12–17) → `11×11` (Sem 18+, teto confortável para tela de iPhone).
    2. **Comprimento médio alvo:** cresce de `4.5` letras (Sem 1) até `6.6` letras (Sem 26).
    3. **Raridade lexical:** distribui palavras cotidianas (1), intermediárias (2) e cultas (3).
    4. **Indireção das dicas:** evolui de dicas diretas (85% na Sem 1) até dicas indiretas/figuradas (75% na Sem 26).

---

## Limitações do iOS e do GitHub Actions

- **Web Push no iPhone:** exige **iOS 16.4+** e só funciona quando o app foi instalado via **Safari → Compartilhar → Adicionar à Tela de Início** (`display-mode: standalone`).
- **Limpeza de armazenamento no iOS:** o Safari/WebKit pode limpar caches de PWAs não usados por ~7 dias. Para mitigar isso, o app solicita `navigator.storage.persist()`, mantém o app shell ultraleve e rebaixa automaticamente os próximos 7 dias (Cache Storage + IndexedDB) toda vez que é aberto online.
- **Atraso do cron do GitHub Actions:** agendamentos `schedule` no GitHub Actions podem sofrer atraso de **3 a 20 minutos** em horários de pico. Por isso, `generator/notify.py` grava o horário real de envio e o atraso exato em minutos em [`data/notify_log.json`](data/notify_log.json).

---

## Comandos Locais & Simulações

```bash
# Gerar os próximos 7 dias e atualizar data/index.json
python3 -m generator.generate

# Simular Semana 1 e Semana 10 (sem alterar index.json)
python3 -m generator.generate --semana 1 --output data/examples/semana-01.json
python3 -m generator.generate --semana 10 --output data/examples/semana-10.json

# Testar envio de notificação em modo simulação
python3 -m generator.notify --dry-run

# Rodar todos os testes automatizados (Sudoku, Cruzadas, Dificuldade, CLI e Service Worker)
python3 -m unittest discover -s tests -p "test_*.py" -v
node --test tests/test_service_worker.mjs

# Montar e servir localmente para testar no navegador
python3 scripts/build_site.py
python3 -m http.server 8080 --directory _site
```
