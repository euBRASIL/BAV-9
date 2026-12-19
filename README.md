# BAV-9 — análise do projeto V2.5

## Visão geral

- Projeto experimental de hardware digital descrito em SystemVerilog.
- A versão V2.5 combina um gerador de dados, RAMs, uma CPU de 260 bits com acumulador de 520 bits e um acelerador para varrer dois conjuntos de dados em paralelo.
- A V2.5 reutiliza o core da V2.4 e mantém sua ISA; o scanner é iniciado por sinais externos do top-level, não por uma nova instrução da CPU.
- O arquivo `BAV9_V2_5.zip` inclui RTL, testbenches, Makefile, changelogs e implementações históricas das versões anteriores.

## Blocos principais

- **`rtl/weight_engine.sv`**: gera 800 pesos, cada um igual ao índice (de 1 a 800) multiplicado por 9.000.000. Agrupa esses pesos em 80 valores de quadrante, somando 10 pesos consecutivos em cada grupo.
- **RAMs**: armazenam os pesos (`800 × 64 bits`) e os quadrantes (`80 × 64 bits`). Na V2.5, `bav9_dual_read_ram.sv` oferece uma porta de escrita e duas portas síncronas de leitura independentes.
- **CPU (`rtl/bav9_v24_core.sv`)**: tem quatro registradores gerais de 260 bits, memória de programa de 256 instruções de 32 bits, ALU, instruções estendidas e acumulador de 520 bits. A execução é single-issue.
- **ALU (`rtl/bav9_alu260.sv`)**: implementa soma, subtração, multiplicação, divisão, módulo e comparação unsigned em operandos de 260 bits.
- **MAC (`rtl/bav9_mac_pipeline.sv`)**: multiplica operandos de 260 bits e soma o produto a um acumulador de 520 bits. O datapath tem três estágios registrados, mas o core espera cada operação terminar antes de avançar; isso não equivale a uma CPU com issue múltiplo.
- **Scanner V2.5 (`rtl/bav9_parallel_scan.sv`)**: lê simultaneamente os 800 pesos e os 80 quadrantes pelas segundas portas das RAMs, mantendo separadas as portas usadas pela CPU. A interface externa reporta estado, erro, total e overflow.

## Testes

- `make test` executa os testbenches de V2.4, V2.5, MAC e ALU.
- O Makefile usa Icarus Verilog (`iverilog`) com SystemVerilog 2012 e `vvp`.
- Os testbenches cobrem a geração do dataset, a proteção contra leitura antes de `dataset_ready`, operações da CPU, MAC, varreduras e overflow do acumulador.

## Observações e pontos de atenção

- **Inconsistência no total do scanner:** a soma dos 800 pesos é `2.883.600.000.000`. Como cada quadrante é a soma de um grupo de 10 desses mesmos pesos, a soma dos 80 quadrantes também é `2.883.600.000.000`. O RTL do scanner soma os dois conjuntos; portanto, seu total combinado deve ser `5.767.200.000.000`. Porém, `tb/tb_v25.sv` e a documentação V2.5 esperam `2.883.600.000.000`. É preciso decidir se o scanner deve combinar pesos e quadrantes ou calcular apenas uma dessas somas, e alinhar o teste e a documentação à semântica escolhida.
- **Proteção durante a varredura:** o top-level impede iniciar o scanner antes de `dataset_ready`, mas não impede explicitamente iniciar a geração novamente enquanto o scanner está ocupado. Como os dados podem ser sobrescritos durante as leituras, o sistema deve evitar essa condição.
- **Escopo matemático descrito:** a descrição inicial do repositório menciona 40 ângulos vetoriais e simetria do número 9. Nos arquivos RTL e na documentação V2.5 examinados, não encontrei implementação ou especificação matemática desses ângulos ou dessa simetria. O que está implementado de forma explícita é a geração linear de pesos e a soma de grupos de 10.
- **Overflow do scanner:** a saída tem 520 bits, mas a soma de 880 valores de 64 bits não alcança essa largura; para os dados atuais, o overflow do total combinado não é esperado. O acumulador de 520 bits da CPU, por outro lado, é usado pelo MAC.

## Estrutura do pacote

- `rtl/`: implementação atual de CPU, ALU, MAC, RAM, gerador e scanner.
- `tb/`: testbenches de integração e de blocos.
- `docs/`: arquitetura e changelogs das versões recentes.
- `legacy/`, `legacy_v21/` e `legacy_v23/`: versões anteriores preservadas como referência.
