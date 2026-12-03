"""
RIP Simulator — projeto acadêmico em arquivo único
==================================================

Implementa uma simulação didática do RIP (Routing Information Protocol):
1. Cadastro de roteadores e enlaces;
2. Inicialização das tabelas de roteamento;
3. Troca periódica/síncrona de vetores entre vizinhos;
4. Atualização pela métrica de saltos;
5. Repetição até a convergência;
6. Falha e recuperação de enlaces;
7. Limite de 15 saltos (16 = inalcançável);
8. Desafios adicionais: Split Horizon e Poison Reverse.

Não é uma implementação interoperável do protocolo RIP real. O programa simula
seu comportamento essencial em memória, sem sockets ou pacotes UDP.

Execução:
    python rip.py
"""

from dataclasses import dataclass
from typing import Dict, Optional, List, Tuple


INFINITY = 16
MAX_HOPS = 15


@dataclass
class Route:
    """Uma entrada da tabela de roteamento."""
    destination: str
    next_hop: Optional[str]
    metric: int

    @property
    def reachable(self) -> bool:
        return self.metric < INFINITY


class Router:
    """Representa um roteador e sua tabela de roteamento."""

    def __init__(self, name: str, network: str):
        self.name = name
        self.network = network
        self.neighbors: Dict[str, bool] = {}  # vizinho -> enlace ativo?
        self.routing_table: Dict[str, Route] = {}

    def __repr__(self) -> str:
        return f"Router({self.name})"


class Network:
    """Gerencia roteadores e enlaces da topologia."""

    def __init__(self):
        self.routers: Dict[str, Router] = {}

    def add_router(self, name: str, network: str) -> None:
        name = name.strip().upper()
        network = network.strip()

        if not name:
            raise ValueError("O nome do roteador não pode ficar vazio.")
        if name in self.routers:
            raise ValueError(f"O roteador {name} já existe.")
        if any(r.network == network for r in self.routers.values()):
            raise ValueError(f"A rede {network} já pertence a outro roteador.")

        self.routers[name] = Router(name, network)

    def connect(self, a: str, b: str) -> None:
        a, b = a.strip().upper(), b.strip().upper()
        if a == b:
            raise ValueError("Um roteador não pode ser conectado a si mesmo.")
        if a not in self.routers or b not in self.routers:
            raise ValueError("Cadastre os dois roteadores antes de conectá-los.")

        self.routers[a].neighbors[b] = True
        self.routers[b].neighbors[a] = True

    def set_link(self, a: str, b: str, active: bool) -> None:
        a, b = a.strip().upper(), b.strip().upper()
        if a not in self.routers or b not in self.routers:
            raise ValueError("Roteador não encontrado.")
        if b not in self.routers[a].neighbors:
            raise ValueError(f"Não existe enlace entre {a} e {b}.")

        self.routers[a].neighbors[b] = active
        self.routers[b].neighbors[a] = active

    def active_neighbors(self, router_name: str) -> List[str]:
        router = self.routers[router_name]
        return sorted(n for n, active in router.neighbors.items() if active)

    def show_topology(self) -> None:
        if not self.routers:
            print("\nNenhum roteador cadastrado.")
            return

        print("\n========== TOPOLOGIA ==========")
        for name in sorted(self.routers):
            router = self.routers[name]
            links = []
            for neighbor, active in sorted(router.neighbors.items()):
                status = "ativo" if active else "INATIVO"
                links.append(f"{neighbor} ({status})")
            print(f"{name} | Rede local: {router.network}")
            print("  Vizinhos: " + (", ".join(links) if links else "nenhum"))
        print("===============================")


class RIPProtocol:
    """Motor de roteamento Distance Vector simplificado."""

    def __init__(self, network: Network):
        self.network = network
        self.split_horizon = False
        self.poison_reverse = False
        self.round_number = 0

    def initialize_tables(self) -> None:
        """Cada roteador conhece sua rede local com métrica zero."""
        for router in self.network.routers.values():
            router.routing_table = {
                router.network: Route(router.network, None, 0)
            }

    def _advertised_vector(self, sender: Router, receiver_name: str) -> Dict[str, int]:
        """
        Monta o vetor enviado por sender a receiver.
        Split horizon omite rotas aprendidas pelo próprio receiver.
        Poison reverse anuncia essas rotas com métrica 16.
        """
        vector: Dict[str, int] = {}
        for destination, route in sender.routing_table.items():
            if route.next_hop == receiver_name:
                if self.poison_reverse:
                    vector[destination] = INFINITY
                elif self.split_horizon:
                    continue
                else:
                    vector[destination] = route.metric
            else:
                vector[destination] = route.metric
        return vector

    def _calculate_round(self) -> Tuple[bool, List[str]]:
        """
        Calcula uma rodada síncrona: todos anunciam as tabelas antigas e as
        novas tabelas são aplicadas ao mesmo tempo.
        """
        old_tables = {
            name: {
                dest: Route(route.destination, route.next_hop, route.metric)
                for dest, route in router.routing_table.items()
            }
            for name, router in self.network.routers.items()
        }

        new_tables = {
            name: {
                dest: Route(route.destination, route.next_hop, route.metric)
                for dest, route in table.items()
            }
            for name, table in old_tables.items()
        }

        events: List[str] = []

        for router_name, router in self.network.routers.items():
            # Redes locais são sempre diretamente conectadas.
            for destination, route in old_tables[router_name].items():
                if route.next_hop is None:
                    new_tables[router_name][destination] = Route(destination, None, 0)

            for neighbor_name in self.network.active_neighbors(router_name):
                neighbor = self.network.routers[neighbor_name]
                advertised = self._advertised_vector(neighbor, router_name)

                for destination, advertised_metric in advertised.items():
                    if destination == router.network:
                        continue

                    candidate = min(INFINITY, advertised_metric + 1)
                    current = new_tables[router_name].get(destination)

                    # Uma rota aprendida pelo vizinho que caiu não é considerada,
                    # pois somente vizinhos com enlace ativo anunciam.
                    if current is None or candidate < current.metric:
                        new_tables[router_name][destination] = Route(
                            destination, neighbor_name, candidate
                        )
                        events.append(
                            f"{router_name}: rota para {destination} via "
                            f"{neighbor_name}, métrica {candidate}"
                        )
                    elif current.next_hop == neighbor_name and candidate != current.metric:
                        # O próximo salto atual informou uma métrica diferente,
                        # inclusive 16 (inalcançável).
                        new_tables[router_name][destination] = Route(
                            destination,
                            neighbor_name if candidate < INFINITY else None,
                            candidate,
                        )
                        events.append(
                            f"{router_name}: atualização de {destination}; "
                            f"métrica {current.metric} -> {candidate}"
                        )

            # Remove rotas inalcançáveis da tabela visual? Não: mantemos métrica
            # 16 para tornar o estado de destino inalcançável observável.
            for destination, route in list(new_tables[router_name].items()):
                if route.metric > INFINITY:
                    new_tables[router_name][destination] = Route(
                        destination, None, INFINITY
                    )

        changed = False
        for name, router in self.network.routers.items():
            before = old_tables[name]
            after = new_tables[name]
            if self._table_signature(before) != self._table_signature(after):
                changed = True
            router.routing_table = after

        self.round_number += 1
        return changed, events

    @staticmethod
    def _table_signature(table: Dict[str, Route]) -> tuple:
        return tuple(sorted(
            (dest, route.next_hop, route.metric)
            for dest, route in table.items()
        ))

    def converge(self, max_rounds: int = 100, verbose: bool = True) -> bool:
        """Executa rodadas até estabilizar ou atingir o limite de segurança."""
        if not self.network.routers:
            print("Cadastre roteadores antes de executar o RIP.")
            return False

        if not any(r.routing_table for r in self.network.routers.values()):
            self.initialize_tables()

        print("\n========== SIMULAÇÃO RIP ==========")
        for _ in range(max_rounds):
            changed, events = self._calculate_round()
            if verbose:
                print(f"\nRodada {self.round_number}:")
                if events:
                    for event in events:
                        print("  " + event)
                else:
                    print("  Nenhuma alteração nas tabelas.")

            if not changed:
                print(f"\nConvergência alcançada na rodada {self.round_number}.")
                print("===================================")
                return True

        print(f"\nA simulação atingiu o limite de {max_rounds} rodadas.")
        print("A rede pode não ter convergido (possível contagem até o infinito).")
        print("===================================")
        return False

    def invalidate_routes_using(self, a: str, b: str) -> None:
        """Marca como inalcançáveis rotas cujo próximo salto era o vizinho removido."""
        for router_name, neighbor_name in ((a, b), (b, a)):
            router = self.network.routers[router_name]
            for destination, route in list(router.routing_table.items()):
                if route.next_hop == neighbor_name:
                    router.routing_table[destination] = Route(
                        destination, None, INFINITY
                    )

    def fail_link(self, a: str, b: str) -> None:
        a, b = a.strip().upper(), b.strip().upper()
        self.network.set_link(a, b, False)
        self.invalidate_routes_using(a, b)
        print(f"\nEnlace {a} <-> {b} desativado.")

    def restore_link(self, a: str, b: str) -> None:
        self.network.set_link(a, b, True)
        print(f"\nEnlace {a} <-> {b} restaurado.")

    def show_tables(self) -> None:
        if not self.network.routers:
            print("\nNenhum roteador cadastrado.")
            return

        print("\n========== TABELAS DE ROTEAMENTO ==========")
        for name in sorted(self.network.routers):
            router = self.network.routers[name]
            print(f"\nRoteador {name} | Rede local: {router.network}")
            print(f"{'DESTINO':<20} {'PRÓXIMO SALTO':<18} {'SALTOS':>7}  STATUS")
            print("-" * 65)

            if not router.routing_table:
                print("Tabela ainda não inicializada.")
                continue

            for destination, route in sorted(router.routing_table.items()):
                next_hop = route.next_hop or ("Direto" if route.metric == 0 else "-")
                status = "Alcançável" if route.reachable else "Inalcançável"
                metric = str(route.metric)
                print(f"{destination:<20} {next_hop:<18} {metric:>7}  {status}")
        print("\n============================================")

    def set_protection(self, split_horizon: bool, poison_reverse: bool) -> None:
        if split_horizon and poison_reverse:
            # Poison reverse é uma forma mais específica de split horizon.
            print("Aviso: Poison Reverse já incorpora a lógica de Split Horizon.")
        self.split_horizon = split_horizon
        self.poison_reverse = poison_reverse
        print(
            "Split Horizon: " + ("ATIVADO" if split_horizon else "desativado")
            + " | Poison Reverse: "
            + ("ATIVADO" if poison_reverse else "desativado")
        )


def read_text(prompt: str) -> str:
    return input(prompt).strip()


def print_menu() -> None:
    print("""
============== RIP SIMULATOR ==============
1. Cadastrar roteador
2. Conectar dois roteadores
3. Exibir topologia
4. Inicializar tabelas de roteamento
5. Executar RIP até convergência
6. Exibir tabelas de roteamento
7. Simular falha de enlace
8. Restaurar enlace
9. Configurar Split Horizon / Poison Reverse
10. Executar cenário de demonstração
0. Sair
============================================
""")


def demo(network: Network, rip: RIPProtocol) -> None:
    """Cria uma topologia pequena para demonstrar o funcionamento."""
    network.routers.clear()
    network.add_router("R1", "192.168.1.0/24")
    network.add_router("R2", "192.168.2.0/24")
    network.add_router("R3", "192.168.3.0/24")
    network.add_router("R4", "192.168.4.0/24")

    network.connect("R1", "R2")
    network.connect("R2", "R3")
    network.connect("R3", "R4")
    network.connect("R1", "R4")

    rip.round_number = 0
    rip.initialize_tables()
    print("\nCenário criado: R1-R2-R3-R4 e enlace R1-R4.")
    network.show_topology()
    rip.show_tables()
    rip.converge()
    rip.show_tables()

    print("\nAgora será simulada a falha do enlace R1-R4.")
    rip.fail_link("R1", "R4")
    rip.converge()
    rip.show_tables()


def main() -> None:
    network = Network()
    rip = RIPProtocol(network)

    while True:
        print_menu()
        option = read_text("Escolha uma opção: ")

        try:
            if option == "1":
                name = read_text("Nome do roteador (ex.: R1): ")
                local_network = read_text("Rede local (ex.: 192.168.1.0/24): ")
                network.add_router(name, local_network)
                print(f"Roteador {name.upper()} cadastrado.")

            elif option == "2":
                a = read_text("Primeiro roteador: ")
                b = read_text("Segundo roteador: ")
                network.connect(a, b)
                print(f"Enlace {a.upper()} <-> {b.upper()} criado.")

            elif option == "3":
                network.show_topology()

            elif option == "4":
                rip.initialize_tables()
                rip.round_number = 0
                print("Tabelas inicializadas.")

            elif option == "5":
                rip.converge()

            elif option == "6":
                rip.show_tables()

            elif option == "7":
                a = read_text("Primeiro roteador do enlace: ")
                b = read_text("Segundo roteador do enlace: ")
                rip.fail_link(a, b)

            elif option == "8":
                a = read_text("Primeiro roteador do enlace: ")
                b = read_text("Segundo roteador do enlace: ")
                rip.restore_link(a, b)

            elif option == "9":
                print("1. Desativar os dois mecanismos")
                print("2. Ativar Split Horizon")
                print("3. Ativar Poison Reverse")
                choice = read_text("Escolha: ")
                if choice == "1":
                    rip.set_protection(False, False)
                elif choice == "2":
                    rip.set_protection(True, False)
                elif choice == "3":
                    rip.set_protection(False, True)
                else:
                    print("Opção inválida.")

            elif option == "10":
                demo(network, rip)

            elif option == "0":
                print("Encerrando o RIP Simulator.")
                break

            else:
                print("Opção inválida. Tente novamente.")

        except ValueError as error:
            print(f"\nErro: {error}")
        except KeyboardInterrupt:
            print("\nOperação interrompida pelo usuário.")
        except Exception as error:
            print(f"\nOcorreu um erro inesperado: {error}")


if __name__ == "__main__":
    main()
