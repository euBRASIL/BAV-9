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

Para avaliar a IAngular base‑40, `evaluate_iangular_choices()` recebe 20 escolhas de 0 a 39, uma por casa angular, e codifica cada escolha como um bloco decimal de quatro posições (`0000`–`0039`). A concatenação é uma string reversível de 80 dígitos; `decode_iangular_nonce()` recupera as escolhas. Cada escolha seleciona um dos 40 pesos da casa, escalado pelo subpeso fixo correspondente. Marcadores na lista de subpesos desativam quadrantes iniciais do grupo: dois no primeiro grupo e um nos grupos 3, 10, 14 e 15; escolhas nesses quadrantes contribuem peso zero. `BlockchainSimulation.launch_iangular()` registra um candidato e suas contribuições num bloco encadeado.

`vedic_multiply_4digit()` valida a aritmética védica vertical-e-cruzada para operandos de quatro dígitos, usando produtos diagonais e carries. O avaliador registra, para cada casa, o bloco base‑40 vezes seu subpeso como produto decimal de oito posições, sem substituir ainda a contribuição angular escalada.

`scalar_multiply_secp256k1(k)` fornece a referência Python de `k·G` em coordenadas Jacobianas usando double-and-add. Um escalar de 256 bits exige até 256 iterações de bits; cada soma/dobra de pontos contém operações modulares de multiplicação e quadrado, não apenas somas. O método é variável no tempo e serve só para validação matemática; não use para escalares secretos ou assinaturas reais.

`BlockchainSimulation.mine_iangular_curve_point(max_attempts)` fixa o primeiro bloco decimal como `0011` e percorre as escolhas válidas restantes sem materializar todo o espaço. Ele testa se `x³+7` é resíduo quadrático módulo `p = 2²⁵⁶−2³²−977`, exigindo também `0 ≤ x < p`. Ao encontrar um `x`, calcula e verifica uma raiz `y`, registra o ponto Jacobiano `(x,y,1)` e o número de tentativas em um único bloco. A busca é determinística, limitada por `max_attempts` e serve apenas como demonstração de pontos da curva; não gera nonce de assinatura ECDSA nem ganha velocidade de busca por usar Merkle. O prefixo `0011` seleciona o segundo quadrante do primeiro grupo, que a máscara atual marca sem contribuição de peso.

### Probabilidade de busca por força bruta

Se cada uma das 20 casas angulares puder escolher independentemente uma entre 40 alternativas, o espaço de combinações é `N = 40^20 ≈ 1,0995 × 10^32` (cerca de 106,44 bits). Assumindo um único alvo e escolhas uniformes, a chance por tentativa é `1/N ≈ 9,095 × 10^-33`. Após `k` tentativas distintas, a probabilidade acumulada é `k/N` para `k ≤ N`; com tentativas aleatórias com reposição, é `1 − (1 − 1/N)^k`. Em uma enumeração sem repetição, o número médio de tentativas até encontrar um alvo uniforme é `(N+1)/2`.

Na busca IAngular atualmente implementada, o prefixo `0011` fixa a primeira escolha e as máscaras deixam 30 alternativas em quatro outras casas; as restantes têm 40. O espaço percorrido é `30^4 × 40^15 ≈ 8,6973 × 10^29` candidatos. O teste de resíduo quadrático não procura um alvo único: para valores distribuídos como elementos do campo, aproximadamente metade satisfaz o teste, então espera-se encontrar um ponto em cerca de duas tentativas, embora a enumeração determinística não garanta esse número.

As probabilidades acima dependem das hipóteses indicadas. Se cada casa simplesmente somar sempre os mesmos 40 pesos fixos, a soma é constante; se combinações diferentes produzirem o mesmo peso, a probabilidade depende dos resultados distintos e de quantas combinações correspondem ao alvo. O espaço IAngular continua muito menor que todos os inteiros de 80 dígitos (`10^80`); representá-lo com 80 dígitos decimais não aumenta a quantidade de candidatos.

### Roteiro para o coprocessador matemático de alto desempenho

Para transformar o protótipo em um coprocessador que opere eficientemente sobre magnitudes de 80 casas decimais, é necessário fechar e validar estas etapas:

1. **Definir a operação final:** distinguir entre magnitude × peso, produtos dos 20 blocos pelos subpesos, soma das contribuições e multiplicação elíptica `k·G`. Especificar operandos, resultado e unidades; essas operações não são intercambiáveis.
2. **Fixar a codificação:** documentar os 20 blocos base‑40 (`0000`–`0039`), o prefixo `0011`, a ordem das casas e a preservação de zeros à esquerda.
3. **Formalizar pesos e máscaras:** registrar os 20 subpesos, as 40 opções de cada casa, os quadrantes inativos e a regra exata de contribuição.
4. **Derivar larguras numéricas:** uma magnitude de até 80 dígitos requer 266 bits; multiplicá-la por um subpeso de até 9.846 pode exigir 280 bits; multiplicar duas magnitudes de 80 dígitos pode exigir 532 bits. Dimensionar também carries e acumuladores das somas.
5. **Escolher aritmética inteira exata:** comparar limbs binários com blocos decimais de quatro dígitos; definir produtos parciais, carries, overflow e redução modular sem ponto flutuante.
6. **Otimizar o caminho de dados:** pré-calcular contribuições por casa/escolha, evitar conversões repetidas entre decimal e inteiro e atualizar incrementalmente apenas as casas que mudaram. A multiplicação védica deve ser medida contra a multiplicação nativa.
7. **Manter separado o domínio secp256k1:** usar `p` para coordenadas e `n` para escalares; especificar fórmulas Jacobianas e não confundir um peso de 80 dígitos com um nonce de assinatura.
8. **Especificar a mineração:** definir uma condição de aceitação objetiva, a enumeração ou amostragem dos candidatos, limites de tentativas e tratamento de repetição. Uma raiz Merkle serve para integridade/prova, não para acelerar a busca.
9. **Manter um modelo de referência:** usar Python para validar ida e volta, limites, carries, máscaras, colisões e casos extremos antes do RTL.
10. **Projetar a interface RTL:** definir sinais, larguras, latência, pipeline, máquina de estados e trade-offs entre área, frequência e throughput.
11. **Verificar o hardware:** comparar resultados RTL com o modelo Python e testar reset, overflow, entradas inválidas e limites de campo.
12. **Medir desempenho:** estabelecer operações ou candidatos por segundo, latência, frequência e recursos, sempre comparando com uma linha de base equivalente.
13. **Aplicar segurança criptográfica:** o código Python atual é referência matemática variável no tempo; escalares secretos e assinaturas reais exigem uma implementação criptográfica constante no tempo e revisada.

O coprocessador em RTL ainda não implementa a IAngular nem a multiplicação escalar descrita acima. A primeira dependência para avançar é fechar a fórmula do item 1; sem ela não é possível dimensionar corretamente datapath, acumuladores ou testes.

## Compatibilidade entre versões

O scanner do pacote V2.5 histórico soma pesos **e** quadrantes, enquanto sua documentação/teste espera apenas uma dessas somas. O scanner ativo foi atualizado para a semântica de partição: retorna `2.883.600.000.000` e falha se os totais de pesos e quadrantes divergirem. A análise registra essa e outras diferenças em [`docs/PROJECT_REVIEW.md`](docs/PROJECT_REVIEW.md).
