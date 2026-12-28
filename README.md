# OFICIJUS Moderno — Padrão TJSP 2026

Aplicação web **100% local e offline** (Python stdlib + SQLite + HTML/CSS/JS puro) para gestão de mandados, certidões, diligências e pré-conferência de mapas para Oficiais de Justiça — projetada como **copiloto local da Controladoria Digital de Mandados (CDM)** do TJSP.

> **Privacidade / LGPD:** nenhum dado real, banco SQLite (`data/*.db`), backup (`*.bak`), arquivo `.mdb`/`.accdb` ou credencial é versionado neste repositório. O servidor escuta exclusivamente em `127.0.0.1`.
>
> **Manual completo:** veja o **[Manual do Usuário (`MANUAL-DO-USUARIO.md`)](MANUAL-DO-USUARIO.md)** com o passo a passo de instalação, uso diário, mapas CDM, UFESP, exceções e backup.
>
> **🎥 Vídeo explicativo:** **[Assistir ao vídeo do manual no Google Drive](https://drive.google.com/file/d/1izvsBABbdyPDl6gGTZAO35ok232yeCwE/view?usp=sharing)** *(também acessível na Tela de Entrada e no menu lateral do app)*.

## ⬇️ Download Direto (.zip) — para quem não usa GitHub

Não precisa entender de GitHub, Git nem banco de dados:

1. **Clique aqui para baixar o arquivo pronto:** **[`OFICIJUS-Moderno-v2.1.zip`](https://github.com/oficijus/oficijus-moderno/releases/latest/download/OFICIJUS-Moderno-v2.1.zip)**
2. **Extraia (descompacte)** a pasta em qualquer lugar do seu computador (ex.: `Documentos\OFICIJUS`).
3. **Dê um duplo clique em `iniciar.bat`.**
   - Na primeira vez, ele **cria o banco local automaticamente** e já abre a **Tela de Entrada** no navegador para você preencher seus dados!
   - *(Único pré-requisito gratuito no Windows: ter o [Python](https://www.python.org/downloads/) instalado — na instalação, marque **"Add python.exe to PATH"**.)*

## História do Projeto — Mensagem do Autor

Olá, colegas!

Meu nome é **Nelson Prado Junior**. Fui oficial de justiça por **40 anos** e hoje estou aposentado.

Durante mais de **20 anos**, construí e evoluí um programa em Microsoft Access que me atendeu muito bem na rotina de mandados, certidões e mapas. No final de **2024**, com a iminência da implantação do **eproc**, comecei a destrinchar e transformar esse sistema para acompanhar os novos rumos da tecnologia. Em **fevereiro de 2025**, chegou a hora de me aposentar — e acabei saindo antes mesmo de ter acesso ao eproc.

Todo este trabalho de atualização foi feito **já aposentado e sem acesso direto ao sistema**. Por isso, deixo este projeto aberto e gratuito para que vocês, que estão na ativa, possam colocá-lo à prova na prática. Fiquem à vontade para **baixar, testar, formular perguntas, solicitar esclarecimentos, fazer críticas e pedir as implantações** que julgarem necessárias.

Um **Feliz Ano Novo e um ótimo 2027** a todos os colegas!

## Principais Recursos

- **Painel do Dia (TJSP 2026):** KPIs clicáveis (em posse, atrasados, réu preso, devolvidos pela Central, SAJPG5 pendente de lançamento manual na CDM, alertas Anti-Devolução, Mapa JG pendente) e indicador da próxima janela de sincronização **`eproc → CDM` (`07h00` / `19h00`)**.
- **Motor Oficial UFESP 2026** (valor editável em *Configurações*):
  - **Com deslocamento:** `3 UFESPs`
  - **Complementar (remoto → deslocamento):** `2 UFESPs`
  - **Remoto / sede do juízo:** `1 UFESP`
  - *(Modo legado opcional preservado em Configurações)*
- **Origem Multi-Sistema:** `SAJPG5`, `eproc` e `SEEU` (com validação de `$cumprimentoNumero` / número próprio do mandado no SEEU).
- **Workflow CDM (Comunicado Conjunto nº 928/2026):** `Rascunho` → `Pronto p/ envio` → `Enviado à CDM` *(com carimbo automático de data/hora)* → `Devolvido pela Central` *(com motivo)* → `Retificado` → `Aprovado / Arquivado` + **ID sequencial**.
- **Checklist Anti-Devolução da Central** *(Infoeproc nº 78, nº 166 e nº 177)*:
  - Separação estrita entre **Data do Cumprimento** (campo) e **Data de Devolução / Juntada**;
  - Fluxo isolado **Devolver sem Cumprimento** com motivo obrigatório (máx. `255` caracteres);
  - Avisos de **Justiça Gratuita (SMG: 1 envio/mês)** e **Justiça Paga (SGF: cancelamento apenas do último lote)**;
  - Qualificação conservadora de endereço (`Ativo` / `Inativo`);
  - Validação de GRD/guia e divergência de UFESP.
- **Sigilo (`0–5` eproc) e `Testemunha Protegida`:** mascara automaticamente nome e endereço ao gerar certidão.
- **Modelos Editáveis + Conversor de TAGs eproc:** inclui *Certidão Positiva/Negativa*, *Unidade Prisional/CDP*, *Hora Certa*, *Diligência Remota (WhatsApp/E-mail)*, *SEEU*, *Pedido de Prazo* e *Autos*, com conversão rápida para TAGs `@GMDATACUMPRIMENTO@`, `@GMNOMEDESTINATARIO@`, etc.
- **Guia Rápido de Exceções** integrado no menu lateral.
- **Importador CSV/TSV** com pré-visualização, mapeamento por cabeçalho e detecção de duplicados.
- **Backup em 1 clique** (`.db`).

## Como executar localmente

Requisito: **Python 3.10+** (sem `pip install` — apenas biblioteca padrão).

```powershell
# 1. Na primeira vez, crie o banco SQLite limpo (sem dados reais):
python init_db.py

# 2. Inicie o servidor local (ou dê duplo clique em iniciar.bat):
python server.py
```

Acesse **http://127.0.0.1:8765** no navegador.

## Autoria e Créditos

Idealizado e criado por **Nelson Prado Junior** ([`oficijus`](https://github.com/oficijus)).

## Licença

Distribuído sob a licença **MIT** — veja o arquivo [`LICENSE`](LICENSE) para mais detalhes. Você pode usar, estudar, modificar e redistribuir este projeto, **mantendo os créditos e o aviso de copyright originais**.
