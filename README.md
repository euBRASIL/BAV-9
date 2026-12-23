# BAV-9

Projeto experimental em SystemVerilog com módulos de coprocessamento matemático, cálculo de ângulos e varredura de dados. Os módulos ativos da árvore principal **não formam um único top-level integrado**; as versões completas da CPU estão preservadas nos pacotes históricos em `releases/archives/`.

## Módulos ativos

- `rtl/bav9_coproc.sv`: operações de ponderação, soma BCD, ângulo e autoverificação.
- `rtl/bav9_angle_opt.v`: conversão otimizada de índice em ângulo, quadrante, trilha e setor.
- `rtl/bav9_parallel_scan.sv`: varredura concorrente de pesos e quadrantes. A semântica atual retorna a soma dos pesos e usa os quadrantes como verificação de partição.

No modo `RAMP_FREE`, o coprocessador atribui ao índice `k` o peso `k × 0,0009`, para `k=1..800`. Assim, cada posição tem um peso distinto; cada quadrante agrega 10 posições e cada rodilho agrega 4 quadrantes (40 posições). O total é variável por modo: a rampa soma `288,36`, enquanto o kernel constante soma `0,72` (valores expressos na escala decimal do módulo). Os subtotais de quadrantes e rodilhos ficam disponíveis em vetores compactados.

Nos comandos `DIGIT_A` e `DIGIT_B`, os 80 dígitos BCD (Q1 no nibble mais significativo) são convertidos, um por ciclo, para um inteiro binário exato de 266 bits em `identifier_value`; `identifier_bcd` também preserva a representação original, incluindo zeros à esquerda. A conversão equivale à soma posicional `Σ dígito[q] × 10^(79-q)`, é injetiva para magnitudes de 0 a `10^80-1` (`10^80 < 2^266`) e não usa redução modular nem soma de hashes. É um identificador determinístico, não um nonce criptográfico ou elemento de campo finito. A rampa geométrica é calculada pela posição; sua soma não é usada como identificador.

A sequência geométrica e os subtotais servem para análise, não para substituir o identificador exato. A sequência que dobra a partir de `0,0009` não atinge `0,72`, e uma sigmoide quantizada não garante ausência de colisões.

## Estrutura

- `rtl/`: módulos ativos.
- `tb/`: testbenches correspondentes aos módulos ativos.
- `docs/`: documentos de origem e análise comparativa do projeto.
- `releases/archives/`: pacotes ZIP originais das versões V1.8 a V2.5, mantidos sem alteração.

## Testes

Com Icarus Verilog instalado, execute:

```sh
make test
```

Os testbenches ativos cobrem o coprocessador (incluindo os subtotais dos 80 quadrantes e 20 rodilhos) e o scanner. O módulo otimizado de ângulos ainda não tem um testbench dedicado.

## Simulação de blockchain e IA

O protótipo em `blockchain_sim/` não usa rede nem consenso distribuído. Cada lançamento recebe uma magnitude decimal de exatamente 80 dígitos, calcula seu identificador exato, classifica-a em 800 faixas logarítmicas (20 rodilhos × 40 setores), acrescenta um bloco ligado por SHA-256 e atualiza um classificador incremental de centroides. O rótulo de treinamento vem da própria classificação geométrica; é uma demonstração reproduzível, não uma IA treinada para prever dados externos.

Execute com um ou mais valores de 80 dígitos:

```sh
python3 -m blockchain_sim <magnitude80> [<magnitude80> ...]
```

O SHA-256 serve apenas para demonstrar encadeamento e detecção de alterações; não há mineração, nonce criptográfico, rede, validação por consenso ou garantia de imutabilidade. `make test` executa também os testes dessa simulação.

O protótipo também expõe `iter_iangular_nonces()`, um gerador determinístico de candidatos decimais de 80 dígitos: primeiro `111…` a `999…`, depois padrões cíclicos `12`, `13`, …, `89` e `1222`, `1333`, …, `8999`. `iter_iangular_nonces_below_quarter()` gera um representante de cada quadrante Q1–Q80 usando os limites logarítmicos existentes, limitado a 25% de `10^80−1` (logo, estritamente abaixo de 50%). Cada candidato é convertido para inteiro exato. Em cada lançamento da simulação, o bloco inclui `weight_nonce`: uma matriz 20×4 onde cada dígito é multiplicado pelo subpeso da sua linha; todos os 20 subpesos começam em 1 e avançam juntos a cada lançamento. A matriz é reversível usando os subpesos registrados, e `magnitude_bcd` preserva os 80 dígitos, inclusive zeros à esquerda. Esta é uma simulação determinística, não treinamento criptográfico nem um nonce ECDSA.

## Compatibilidade entre versões

O scanner do pacote V2.5 histórico soma pesos **e** quadrantes, enquanto sua documentação/teste espera apenas uma dessas somas. O scanner ativo foi atualizado para a semântica de partição: retorna `2.883.600.000.000` e falha se os totais de pesos e quadrantes divergirem. A análise registra essa e outras diferenças em [`docs/PROJECT_REVIEW.md`](docs/PROJECT_REVIEW.md).
