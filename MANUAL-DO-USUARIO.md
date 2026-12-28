# Manual do Usuário — OFICIJUS Moderno (Padrão TJSP 2026)

Guia prático para Oficiais de Justiça utilizarem o **OFICIJUS Moderno** no dia a dia como **copiloto local da Controladoria Digital de Mandados (CDM)**, com cálculo **UFESP**, suporte multi-sistema (**SAJPG5**, **eproc** e **SEEU**) e pré-validação **Anti-Devolução**.

> **🎥 Vídeo explicativo:** **[Clique aqui para assistir ao vídeo do manual (Google Drive)](https://drive.google.com/file/d/1izvsBABbdyPDl6gGTZAO35ok232yeCwE/view?usp=sharing)** — também disponível pelo botão **`▶ Assistir vídeo explicativo`** na Tela de Entrada e **`🎥 Vídeo do Manual`** no menu lateral do sistema.

---

## 1. Visão Geral e Privacidade

- O sistema roda **100% no seu próprio computador** (`http://127.0.0.1:8765`), usando **SQLite** e apenas a biblioteca padrão do Python.
- **Nenhum dado de processo, parte, endereço ou matrícula sai do seu computador.**
- Não há login externo, mensalidade, raspagem de tela nem armazenamento de senhas/certificados digitais do TJSP.

---

## 2. Instalação e Primeiro Acesso

### Requisitos
- **Python 3.10 ou superior** instalado no computador (não é necessário rodar `pip install`).

### Opção mais fácil (Download direto `.zip` — sem precisar saber GitHub)
1. Baixe **[`OFICIJUS-Moderno-v2.1.zip`](https://github.com/oficijus/oficijus-moderno/releases/latest/download/OFICIJUS-Moderno-v2.1.zip)**.
2. Clique com o botão direito no `.zip` → **Extrair Tudo...** (ex.: em `Documentos\OFICIJUS`).
3. Dê um duplo clique em **`iniciar.bat`**.
   - Ele cria automaticamente o banco SQLite limpo no primeiro uso e já abre o navegador na **Tela de Entrada**!
   - *(Se o Windows avisar que o Python não está instalado, baixe gratuitamente em [python.org/downloads](https://www.python.org/downloads/) e marque a caixinha **"Add python.exe to PATH"** durante a instalação.)*

### Opção para quem usa Git (avançado)
1. Baixe ou clone o repositório:
   ```bash
   git clone https://github.com/oficijus/oficijus-moderno.git
   cd oficijus-moderno
   ```
2. Na **primeira vez**, crie o banco de dados local limpo:
   ```bash
   python init_db.py
   ```
3. Para abrir o sistema:
   - **Windows:** dê um duplo clique em **`iniciar.bat`**.
   - **Qualquer sistema:** execute `python server.py` e acesse **http://127.0.0.1:8765**.

### Tela de Entrada (Primeiro Acesso)
No primeiro uso, será exibida automaticamente a tela **"Bem-vindo ao OFICIJUS Moderno"**:
- **Campos obrigatórios:** *Nome completo*, *Matrícula TJSP* e *Cidade / Comarca*.
- **Campos opcionais:** *Lotação (Central / SADM / Vara)*, *Endereço*, *RG*, *Nº da Conta / Banco* e *Valor da UFESP* (pré-preenchido com `R$ 38,42`).
- Clique em **Salvar e Entrar no Sistema →**. Seus dados ficam gravados localmente e passam a preencher certidões, mapas e cabeçalhos automaticamente.

> Você pode alterar qualquer dado posteriormente em **Configurações**.

---

## 3. Painel do Dia

A tela inicial reúne os indicadores operacionais clicáveis:
- **Próxima sincronização automática `eproc → CDM`:** exibe a próxima janela fixa (**`07h00`** ou **`19h00`** — *Infoeproc nº 78*). A integração não é instantânea.
- **Em posse do Oficial / Atrasados / Réu Preso (em aberto):** atalhos diretos para a lista filtrada.
- **Devolvidos pela Central:** mandados que retornaram na CDM para correção/reenvio (*Comunicado Conjunto nº 928/2026*).
- **SAJPG5 p/ lançar na CDM:** lembrete dos mandados do SAJPG5, que ainda exigem inserção manual na CDM.
- **Anti-Devolução (Ativos):** quantidade de erros e avisos nos mandados ainda não arquivados.
- **Mapa JG Pendente** e **UFESP Oficial**.

---

## 4. Gerenciando Mandados

Clique em **+ Novo Mandado** (no topo) ou em **Abrir** em qualquer linha da tabela **Mandados**.

### Busca e filtros
Você pode combinar:
- Busca livre (*processo, SAJ, nº mandado SEEU, autor, réu, endereço, texto da certidão*);
- **Origem:** `SAJPG5`, `eproc`, `SEEU`;
- **Status CDM:** `Rascunho`, `Pronto p/ envio`, `Enviado CDM`, `Devolvido Central`, `Retificado`, `Aprovado`;
- **Posse:** *Em posse* ou *Devolvidos*;
- **Modalidade:** *Justiça Gratuita*, *Fazenda*, *Guia / Paga*;
- **Atalhos:** *Atrasados*, *SAJPG5 p/ lançar CDM*, *Devolvidos pela Central*, *Devolvidos hoje*, *Margeados / Falta*.

### As 4 abas do painel lateral

#### Aba `Dados`
- **Sistema de Origem (`SAJPG5`, `eproc`, `SEEU`)** e **`Nº Mandado / $cumprimentoNumero`** (obrigatório para processos do SEEU).
- Partes, CPF, telefone, ação, vara, zona, classificação (*Réu Preso*, *Comum*, *Urgente*, *Plantão*), endereço, bairro, distância (km), carga, vencimento, audiência, finalidade, bem, depositário e advogado.
- **Status do Endereço:** mantenha **`Ativo`** em ausências temporárias. Só marque **`Inativo`** quando houver certeza de mudança definitiva ou não residência (*Infoeproc nº 166*).
- **Nível de Sigilo (`0–5` do eproc):**
  - `0` Autos Públicos • `1` Segredo de Justiça • `2` Restrito à Procuradorias • `3` Restrito à Vara • `4` Restrito a alguns usuários • `5` Restrito ao Juiz.
- **`Testemunha Protegida`:** quando marcado, oculta automaticamente o nome e endereço do destinatário ao gerar a certidão.

#### Aba `Certidão & Atos`
- **Regra crítica — datas separadas (*Infoeproc nº 78 e nº 166*):**
  - **`Data do Cumprimento (campo)`:** data **efetiva** em que o ato foi praticado em campo. É esta data que a CDM utiliza (mês fechado de 1º a 31) e que impacta prazos (ex.: Juizados Especiais). **Nunca** é preenchida automaticamente com "hoje".
  - **`Data de Devolução / Juntada`:** data em que você devolveu/protocolou a certidão.
- **Situação**, **Resultado** (`Pendente`, `Positiva`, `Negativa`), **Nº de Atos**, **Texto da Certidão** e **Justificativa**.
- **Controle CDM:** status atual, carimbo automático de **data/hora de envio** e campo para registrar o **motivo de devolução pela Central** quando houver necessidade de retificação.
- **Painel Anti-Devolução:** exibe em tempo real erros (`⛔`) e avisos (`⚠️`) antes de enviar o mapa.

#### Aba `Guia & Valores`
- **Cálculo Oficial UFESP:**
  - **Com deslocamento:** `3 UFESPs` (ex.: `R$ 115,26` com UFESP `R$ 38,42`)
  - **Complementar (remoto → deslocamento):** `2 UFESPs` (ex.: `R$ 76,84`)
  - **Exclusivamente remoto / sede:** `1 UFESP` (ex.: `R$ 38,42`)
- Ao informar os valores depositados (*Caixa* / *Banespa*) e a **GRD / Guia**, o sistema calcula automaticamente:
  - **À Receber**, **Depositado**, **Falta (Margeado)** e **Resta (Excedente)**.

#### Aba `Emitir Doc.`
1. Escolha o modelo desejado (*Certidão Positiva*, *Negativa*, *CDP/Presídio*, *Hora Certa*, *Diligência Remota WhatsApp/E-mail*, *SEEU*, *Pedido de Prazo*, *Autos*).
2. Clique em **Gerar Pré-visualização**.
3. Clique em **🖨️ Imprimir / Salvar PDF** ou **📋 Copiar Texto**.

> Dica: como os modelos já começam com `"Certifico eu, ... e ali sendo:"`, no campo *Texto da Certidão / Procedimento* basta escrever diretamente o ato praticado (ex.: `"citei pessoalmente o destinatário..."`).

### Ações em Lote
Na lista de **Mandados**, marque as caixas à esquerda de vários registros para:
- **✍️ Certificar / Atualizar em Lote** (resultado, nº de atos, data de devolução, texto padrão, status CDM e sistema de origem);
- **🏛️ Marcar Enviados à CDM** (registra automaticamente data e hora do envio).

---

## 5. Devolução sem Cumprimento (*Infoeproc nº 177*)

No painel lateral de um mandado já salvo, há o botão separado **`↩️ Devolver s/ Cump.`**:
1. Clique em **`↩️ Devolver s/ Cump.`**.
2. Preencha o **Motivo obrigatório** (máximo de **255 caracteres**).
3. Confirme.

> **Atenção:** no eproc, **NÃO** use a tela comum de *Certificar* para devolver mandado sem cumprimento — isso trava o item de condução e gera ressarcimento indevido na CDM. Use sempre o ícone próprio de seta anti-horária (*Devolver sem cumprimento*), que gera o localizador `MAND SEM CUMPRIMENTO`.

---

## 6. Mapas & Fechamento (CDM)

Acesse **Mapas & Fechamento (CDM)** no menu lateral. Estão disponíveis as abas:
- **Mapa Mensal — Justiça Gratuita (SMG)**
- **Mapa Fazenda**
- **Mapa Guias — Justiça Paga (SGF)**
- **Justificativa (> 1 ato)**
- **Margeados / Complemento UFESP**
- **Devolvidos Hoje**
- **Devolvidos pela Central (CDM)**

### Regras importantes exibidas na própria tela
- **Justiça Gratuita (SMG):** a CDM permite **apenas 1 único envio por mês/Oficial**. Só feche/envie ao final do mês.
- **Justiça Paga (SGF):** aceita múltiplos envios no mês, mas a exclusão na CDM **cancela apenas o último mapa enviado**.

### Botões úteis
- **📋 Copiar p/ CDM:** copia os registros visíveis em formato tabulado (Excel/conferência).
- **⬇ CSV:** baixa planilha `.csv` (UTF-8 com BOM, compatível com Excel) incluindo ID sequencial, origem, status CDM, UFESPs, GRD e alertas Anti-Devolução.
- **🖨️ Imprimir:** gera versão limpa para impressão ou PDF.
- **🏛️ Marcar Enviados CDM:** atualiza o status com data/hora e avisa se ainda houver erros Anti-Devolução.
- **📦 Arquivar / Desarq.:** marca os itens aprovados na CDM (ou desarquiva como *Retificado*).

---

## 7. Modelos de Documentos e TAGs do eproc

Na aba **Modelos**, você pode criar, editar e excluir seus próprios modelos clicando nos botões de campos automáticos (`{{PROCESSO}}`, `{{AUTOR}}`, `{{REU}}`, `{{ENDERECO}}`, `{{NOME_OFICIAL}}`, `{{LOTACAO}}`, `{{MATRICULA}}`, `{{DATA_HOJE}}`, etc.).

- **`🔄 Copiar c/ TAGs eproc`:** converte rapidamente os campos do modelo para TAGs nativas do eproc (`@GMDATACUMPRIMENTO@`, `@GMNOMEDESTINATARIO@`, `@GMENDERECO@`, etc.), facilitando colar em *Textos-Padrão* (`ALT+T`).

---

## 8. Importar Central e Rotas / Ruas

- **Importar Central:** cole linhas com cabeçalho copiadas do Excel/SAJ/eproc/SEEU ou envie um arquivo `.csv`/`.tsv`. Escolha a origem padrão, clique em **Pré-visualizar** e depois em **Confirmar Importação**. Duplicidades são detectadas automaticamente.
- **Rotas / Ruas:** cadastro rápido de ruas, partes e observações recorrentes de certidão.

---

## 9. Guia Rápido de Exceções

No menu lateral, clique em **`🆘 Guia de Exceções`** para consultar na hora:
- Sincronização `eproc → CDM` (`07h00 / 19h00`) e regras SMG/SGF;
- **Erro de sequencialidade (eproc):** solicitar reativação temporária ao Cartório;
- **Complementação (eproc):** *Gestão de Mandados → Mandados Devolvidos → Complementar certificação*;
- **Mandado fora da fila (SAJ-PG5):** *Expediente → Emissão de Documentos*;
- **Retificação (SAJ-PG5):** *Visualizar autos → Tornar sem efeito*;
- **SEEU:** abrir pela data/hora de ordenação, datas de 1ª/2ª/3ª tentativas posteriores à expedição e anexo **PDF até 5 MB**.

---

## 10. Configurações e Backup

Em **Configurações**, você gerencia:
- Seus dados pessoais/funcionais (Nome, Comarca, Matrícula, Lotação, Endereço, RG, Conta);
- **Valor da UFESP** (atualize anualmente em caso de reajuste);
- **Modo de Cálculo:** *UFESP Oficial TJSP (3U / 2U / 1U)* ou *Legado (Atos × Preço + Gasolina)*.

### Backup dos seus dados
- Clique em **⬇ Backup do Banco** (na barra lateral ou em *Configurações*) para baixar uma cópia completa do arquivo `.db`.
- Para restaurar em outro computador, basta substituir o arquivo `data/oficijus.db` pelo backup salvo (com o servidor fechado).

---

## Autoria e Licença

Idealizado e criado por **Nelson Prado Junior** ([`oficijus`](https://github.com/oficijus)).  
Distribuído sob a **Licença MIT** — veja o arquivo [`LICENSE`](LICENSE).
