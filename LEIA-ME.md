# OFICIJUS Moderno

Sistema local e moderno de gestão de mandados, certidões e mapas para Oficial de Justiça — migrado do banco antigo `maio 2021.mdb` para **SQLite** (100% offline, sem depender de Microsoft Access nem de internet).

## Como abrir

Dê um duplo clique em **`iniciar.bat`** (ele inicia o servidor local em `http://127.0.0.1:8765` e abre o navegador automaticamente).

## O que foi corrigido em relação ao Access antigo

- **Banco normalizado** (`configuracoes_oficial`, `mandados`, `certidoes`, `guias_pagamentos`, `rotas_ruas`, `modelos_documentos`, `importacoes_log`) com chaves estrangeiras e índices.
- **Fim do bug `DEVOLUÇÃO = Yes`**: data de devolução e flag `devolvido` agora são separadas e reconciliadas automaticamente.
- **Fim das flags duplicadas**: `Positiva`/`Negativa` e `certpositiva`/`certnegativa` viraram um único campo validado `resultado` (`pendente`, `positiva`, `negativa`).
- **Cálculos numéricos corretos**: valores monetários e `num_atos` são números reais, com cálculo automático de *À Receber*, *Depositado*, *Falta (Margeado)* e *Resta*.
- **Dados do Oficial centralizados**: nome, comarca, RG, matrícula, conta e valores padrão cadastrados uma única vez em *Configurações*.
- **Importação da Central corrigida**: mapeamento automático por nome de coluna (sem `Vara -> Foneadv`), pré-visualização e proteção contra duplicados.
- **Modelos editáveis**: substitui os relatórios/macros engessados por modelos prontos para imprimir/PDF com campos automáticos (`{{PROCESSO}}`, `{{AUTOR}}`, `{{REU}}`, `{{ENDERECO}}`, etc.).
- **Backup em 1 clique**: botão *Backup do Banco* baixa uma cópia `.db` completa.

## Privacidade

O servidor escuta **apenas em `127.0.0.1` (seu próprio computador)**. Nenhum dado sai da máquina.
