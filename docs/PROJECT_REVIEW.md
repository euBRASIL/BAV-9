# Análise comparativa do BAV-9

## Inventário e separação dos componentes

O repositório de origem contém três módulos RTL, dois testbenches, dois textos de apoio e sete pacotes ZIP. Os módulos foram organizados em `rtl/` e os testbenches em `tb/`; os textos originais estão em `docs/`; os ZIPs foram preservados em `releases/archives/`.

Os arquivos ativos representam uma linha de desenvolvimento separada dos projetos completos de CPU empacotados nos ZIPs. Não há um top-level que integre `bav9_coproc`, `bav9_angle_opt` e `bav9_parallel_scan`, portanto eles permanecem como blocos independentes em vez de serem combinados artificialmente.

## Comparação entre módulos ativos

| Arquivo | Responsabilidade | Teste associado |
| --- | --- | --- |
| `rtl/bav9_coproc.sv` | Ponderação, soma dos dígitos BCD, cálculo de ângulo e autoverificação | `tb/tb_bav9_coproc.v` |
| `rtl/bav9_angle_opt.v` | Redução do índice módulo 800 e geração de ângulo/índices | Ainda sem testbench dedicado |
| `rtl/bav9_parallel_scan.sv` | Soma dos pesos e verificação de que os quadrantes particionam a mesma soma | `tb/tb_bav9_parallel_scan.sv` |

O bloco de ângulos otimizado implementa a mesma família de saídas do comando de ângulo do coprocessador, mas usa uma redução sequencial sem divisor. Os dois módulos não são instâncias um do outro e seus comportamentos ainda não são comparados por um teste comum.

No modo `RAMP_FREE`, o peso da posição `k` é `k × 0,0009` (1 ≤ k ≤ 800). Cada quadrante soma 10 posições; cada rodilho soma quatro quadrantes. Os subtotais são expostos em vetores compactados, com o grupo 1 nos bits menos significativos. Nos comandos `DIGIT_A/B`, o coprocessador converte a magnitude BCD para um inteiro binário de 266 bits por Horner (80 ciclos), equivalente a `Σ dígito[q] × 10^(79-q)`; `identifier_bcd` também preserva a string exata, inclusive zeros à esquerda. Como `10^80 < 2^266`, o valor numérico é injetivo no intervalo de 0 a `10^80-1`, sem redução modular. É um identificador determinístico, não um nonce criptográfico ou elemento de campo finito. A rampa geométrica permanece independente dos dígitos: o total da rampa não é o identificador.

A sequência dobrada `0,0009 → 0,0018 → 0,0036 → ...` salta de `0,4608` para `0,9216`, portanto não chega a `0,72`. A sigmoide não participa da identidade porque quantização/saturação pode mapear entradas diferentes para o mesmo valor.

## Comparação das versões arquivadas

- `BAV9_V1_8.zip` e `BAV9_V1_9.zip` preservam as versões 1.x; o ZIP V1.9 contém cópias do conteúdo V1.8 além dos arquivos da V1.9.
- `BAV9_V2_0.zip`, `BAV9_V2_2.zip`, `BAV9_V2_3.zip`, `BAV9_V2_4.zip` e `BAV9_V2_5.zip` preservam as linhas completas da CPU e seus testbenches.
- A comparação por conteúdo/hash encontrou várias cópias idênticas de RTL e testbenches entre snapshots, inclusive ALU, RAM, gerador de pesos e cores V2.0–V2.3. As pastas `legacy`, `legacy_v21` e `legacy_v23` repetem arquivos que também aparecem na árvore principal desses pacotes; os ZIPs foram mantidos intactos para não apagar histórico.
- O scanner do pacote V2.5 e o scanner ativo têm interfaces e contratos diferentes. O pacote V2.5 soma os dois fluxos; o módulo ativo parametrizado trata os quadrantes como uma verificação redundante da soma dos pesos.

## Divergências e validação

1. **Total do scanner V2.5:** a soma dos 800 pesos é `2.883.600.000.000`; a soma dos 80 quadrantes também é `2.883.600.000.000`. O scanner V2.5 soma ambos e produz `5.767.200.000.000`, mas `tb_v25.sv` falha esperando `2.883.600.000.000`. A implementação ativa segue a semântica de partição e valida que os dois totais sejam iguais.
2. **Regressão V2.5:** `make test` do pacote histórico também falha ao compilar `tb_v24.sv`, que passa seis argumentos a uma função declarada com cinco. Os testes de MAC e ALU desse pacote passam.
3. **Largura do scanner ativo:** a versão de origem truncava cada amostra para `ACC_W` antes da soma. Uma amostra maior que o acumulador podia perder seus bits altos sem sinalizar overflow. O scanner ativo agora mantém largura suficiente para detectar tanto carry da soma quanto bits de entrada acima de `ACC_W`; o caso está coberto pelo teste T6.
4. **Escopo matemático:** `README_ORIGINAL.md` e `Logica.txt` descrevem a motivação matemática, enquanto os módulos implementam operações digitais específicas. A descrição conceitual não deve ser interpretada como prova formal de todas as propriedades afirmadas.
5. **Testes ativos:** os testbenches do coprocessador e scanner passam com Icarus Verilog; o coprocessador verifica os extremos da conversão BCD/binária, os subtotais distintos de quadrantes/rodilhos e a preservação do BCD. `bav9_angle_opt.v` ainda precisa de teste dedicado para cobrir a redução e todos os índices de saída.

## Resultado

A organização deixa explícita a distinção entre os módulos atuais, documentos de conceito e snapshots históricos; preserva os arquivos de lançamento originais; e fornece `make test` para as duas suítes ativas. As discrepâncias de semântica e falhas encontradas nos pacotes históricos ficam registradas sem modificar os ZIPs.
