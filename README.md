# RIP Simulator

Simulador didático do protocolo de roteamento **RIP (Routing Information Protocol)**, desenvolvido em Python como **Módulo A** do projeto *Simulador de protocolos de roteamento (RIP, OSPF e BGP)*.

> **Aviso:** este projeto **não** é uma implementação interoperável do RIP real. Ele simula o comportamento essencial do protocolo (vetor de distância, métrica em saltos, convergência) inteiramente em memória, sem sockets nem pacotes UDP.

## Equipe

| Nome | Matrícula |
|---|---|
| Ian Caio Pinheiro da Frota | 2025012391 |
| Lucas Matheus de Siqueira Ribeiro da Silva | 2025027492 |
| Mateus Silva Carvalho | 2025050632 |
| Larissa Alves da Cunha | 2026000081 |
| Renan Albuquerque Santos | 2025012480 |

## O que o simulador faz

1. Cadastro de roteadores (cada um com sua rede local) e de enlaces entre eles.
2. Inicialização das tabelas de roteamento: cada roteador conhece apenas sua rede local, com métrica 0.
3. Troca **síncrona** de vetores de distância entre vizinhos, em rodadas.
4. Atualização das rotas pela métrica de **saltos** (`métrica do vizinho + 1`).
5. Repetição das rodadas até a **convergência** (nenhuma tabela muda).
6. **Falha e recuperação de enlaces**.
7. Limite de **15 saltos**: métrica **16 = inalcançável** (infinito do RIP).
8. Desafios adicionais: **Split Horizon** e **Poison Reverse**.

## Requisitos e execução

- Python 3.7 ou superior (usa apenas a biblioteca padrão; não há dependências).

```bash
python rip1.py
```

O programa abre um menu interativo no terminal.

## Menu

| Opção | Ação |
|---|---|
| 1 | Cadastrar roteador (nome e rede local, ex.: `R1` e `192.168.1.0/24`) |
| 2 | Conectar dois roteadores |
| 3 | Exibir topologia |
| 4 | Inicializar tabelas de roteamento |
| 5 | Executar RIP até a convergência |
| 6 | Exibir tabelas de roteamento |
| 7 | Simular falha de enlace |
| 8 | Restaurar enlace |
| 9 | Configurar Split Horizon / Poison Reverse |
| 10 | Executar cenário de demonstração |
| 0 | Sair |

**Fluxo típico:** cadastrar roteadores (1) → conectá-los (2) → inicializar tabelas (4) → executar RIP (5) → ver tabelas (6). Depois, é possível derrubar um enlace (7), reconverger (5) e restaurá-lo (8).

Validações implementadas: nome de roteador vazio ou repetido, rede local já usada por outro roteador, roteador conectado a si mesmo, enlace entre roteadores não cadastrados e falha em enlace inexistente.

## Como funciona

### Estrutura do código (`rip1.py`)

| Classe / função | Papel |
|---|---|
| `Route` | Uma entrada da tabela: destino, próximo salto e métrica. É alcançável se a métrica for menor que 16. |
| `Router` | Roteador com nome, rede local, vizinhos (enlace ativo ou não) e tabela de roteamento. |
| `Network` | Gerencia roteadores e enlaces: cadastro, conexão, ativação/desativação de enlaces e exibição da topologia. |
| `RIPProtocol` | Motor do protocolo: inicialização, rodadas, convergência, falhas, Split Horizon e Poison Reverse. |
| `demo()` | Cenário pronto de demonstração (opção 10). |
| `main()` | Menu interativo e tratamento de erros. |

### Algoritmo de uma rodada

Cada rodada é **síncrona**: todos os roteadores anunciam suas tabelas *antigas* e as novas tabelas são aplicadas ao mesmo tempo. Para cada roteador e cada vizinho com enlace ativo:

1. O vizinho monta o vetor de anúncio (aplicando Split Horizon ou Poison Reverse, se ativados).
2. Para cada destino anunciado, a métrica candidata é `min(16, métrica anunciada + 1)`.
3. A rota é atualizada se for nova, se for **melhor** que a atual, ou se o **próximo salto atual** informar uma métrica diferente (inclusive 16).
4. Métricas acima de 16 são limitadas a 16 (inalcançável). As rotas inalcançáveis continuam na tabela com métrica 16, para que o estado fique visível.

A simulação para quando uma rodada não altera nenhuma tabela (**convergência**) ou ao atingir 100 rodadas, caso em que avisa que a rede pode estar em contagem até o infinito.

### Falha de enlace

Ao derrubar um enlace `A <-> B`, o enlace é marcado como inativo e as rotas de `A` cujo próximo salto era `B` (e vice-versa) são marcadas como inalcançáveis (métrica 16). Em seguida, ao executar o RIP, a rede busca caminhos alternativos.

### Split Horizon e Poison Reverse

| Modo | Comportamento ao anunciar a um vizinho |
|---|---|
| Desativado | Anuncia todas as rotas normalmente. |
| **Split Horizon** | **Omite** as rotas aprendidas por esse mesmo vizinho. |
| **Poison Reverse** | Anuncia essas rotas com métrica **16**. |

Os dois servem para evitar laços de roteamento e a contagem até o infinito. Poison Reverse já incorpora a ideia do Split Horizon, por isso a opção 9 permite ativar um ou outro, não os dois ao mesmo tempo.

Em um teste com a topologia linear `R1 - R2 - R3` e a queda do enlace `R2 - R3`, sem proteção a rede levou cerca de 15 rodadas para reconverger (contagem até o infinito). Com Split Horizon ou com Poison Reverse, levou 2 rodadas.

## Cenário de demonstração (opção 10)

Topologia: anel `R1 - R2 - R3 - R4 - R1`, cada roteador com uma rede `192.168.X.0/24`.

```
R1 (192.168.1.0/24) --- R2 (192.168.2.0/24)
 |                        |
R4 (192.168.4.0/24) --- R3 (192.168.3.0/24)
```

**1. Convergência inicial:** em 3 rodadas (rodada 1: rotas de 1 salto; rodada 2: rotas de 2 saltos; rodada 3: nenhuma alteração). Tabela final de R1:

| Destino | Próximo salto | Saltos |
|---|---|---|
| 192.168.1.0/24 | Direto | 0 |
| 192.168.2.0/24 | R2 | 1 |
| 192.168.3.0/24 | R2 | 2 |
| 192.168.4.0/24 | R4 | 1 |

**2. Falha do enlace R1 - R4:** a rede reconverge na rodada 5. R1 passa a chegar em `192.168.4.0/24` via R2 com 3 saltos (R1 → R2 → R3 → R4), e R4 passa a chegar em `192.168.1.0/24` via R3 com 3 saltos.

## Limitações

- Simulação em memória: não há sockets, pacotes UDP, formato de mensagem RIP nem temporizadores reais (update, timeout, garbage collection).
- Rodadas síncronas, o que simplifica a análise mas difere da operação assíncrona do protocolo real.
- Métrica única (saltos), com custo 1 por enlace.
- Os mecanismos de proteção (opção 9) são exclusivos: ativa-se Split Horizon **ou** Poison Reverse.
