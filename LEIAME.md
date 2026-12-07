# Minhas Loterias

Aplicativo para acompanhar as loterias da Caixa. Ele abre no navegador, mas roda só no seu computador.

- **Cadastrar jogo:** você marca os números num volante, como na lotérica. Pode jogar o mesmo jogo por vários concursos seguidos (teimosinha), dar um nome ao jogo e escolher o Time do Coração ou o Mês da Sorte.
- **Meus jogos:** mostra todos os seus jogos. Depois do sorteio, cada um diz quantos acertos fez e se foi premiado, com o valor do prêmio. As dezenas acertadas ficam coloridas.
- **Início:** traz a data e o prêmio estimado do próximo sorteio das 11 modalidades da Caixa, os jogos que estão aguardando e um aviso quando algum jogo é premiado.
- **Sugestões e análise:** mostra o jogo sugerido para o próximo concurso de cada loteria e os três testes (qui-quadrado, autocorrelação e Monte Carlo) com todo o histórico. Tem também como a análise foi mudando a cada concurso novo e quantos acertos as sugestões anteriores fizeram.
- **Resultados:** os últimos resultados de cada loteria, com os prêmios por faixa.

Enquanto o app estiver aberto, ele busca os resultados na Caixa sozinho: assim que abre, a cada 30 minutos e, quando passa o horário de um sorteio, 10 minutos depois e a cada 5 minutos até a Caixa publicar o resultado. O tempo até a próxima busca aparece no topo. Você também pode clicar em **Atualizar agora**.
**Nada é apagado:** cada concurso novo entra no histórico, e a análise seguinte usa todos (10, depois 11, 12...).

As loterias com cadastro e análise são Mega-Sena, Lotofácil, Quina, Timemania, Dia de Sorte e Lotomania. A agenda mostra as 11 modalidades: essas seis, mais Dupla Sena, Super Sete, +Milionária, Federal e Loteca.

## Revisa 30

A aba **Revisa 30** mostra o que aconteceu nos últimos 30 concursos de cada loteria, sempre ao lado do que o puro acaso daria:
- **Padrões:** baixas/altas, números de calendário (até 31), pares, soma, sequências (ex.: 14-15), repetidas do concurso anterior e frequência das dezenas. Cada um com observado × esperado e veredito ("dentro do acaso" ou "incomum", este só com p abaixo do limite corrigido por Bonferroni).
- **De um concurso para o outro:** mais e menos sorteadas, as que mais repetiram de um concurso para o seguinte e o último resultado.
- **Montar jogo:** você fixa as dezenas que quiser (tocando ou com os atalhos) e o motor completa o resto do jogo, equilibrado. O jogo cadastrado fica marcado como "Revisa 30".

Cada sorteio é independente: o que saiu nos últimos 30 não muda a chance do próximo. Num teste com sorteios de puro acaso, as "mais sorteadas" saíram 7 vezes em 30 concursos contra 3 esperadas, sem nenhum padrão real. Por isso o **Pós-sorteio** mede os jogos do Revisa 30 em duas linhas próprias: o jogo inteiro e só as dezenas fixadas. Com o tempo, os resultados mostram se esse método acerta mais que o acaso.

Números até 31 não saem mais que o acaso, mas são muito mais jogados (datas): fugir deles não aumenta a chance de acertar; diminui a chance de dividir o prêmio.

## Pós-sorteio

A aba **Pós-sorteio** audita os resultados e compara os seus acertos com o puro acaso. Ela não gera nem altera jogos ou sugestões.

- **Último concurso de cada loteria:** resultado (oficial ou não oficial), validação (número do concurso, data, quantidade de dezenas, repetições, faixa), ordem da extração quando a fonte informa, e acertos de cada bilhete e da sugestão do app ("2 de 6 · esperado 0,60").
- **Só conta o que foi registrado antes do horário do sorteio.** Bilhetes cadastrados depois aparecem, mas não entram nas estatísticas. Da sugestão do app vale a versão que estava em vigor no horário do sorteio.
- **Desempenho acumulado:** média de acertos observada × esperada (hipergeométrica: n × K ÷ U), faixa de 95% do acaso, p e veredito, separado por loteria e por origem (meus jogos × sugestões do app). A variância considera que bilhetes do mesmo concurso dividem o mesmo sorteio. Limite corrigido por Bonferroni. O veredito só aparece com 30 concursos independentes (não bilhetes: bilhetes do mesmo concurso dividem o mesmo sorteio); a tabela mostra as duas contagens. Gráfico dos acertos acumulados acima/abaixo do esperado, com a faixa do acaso.
- **Relatório automático:** quando a Caixa confirma um resultado, o app grava um relatório do concurso (resultado, validação, o que cada fonte leu, divergências, bilhetes com data de cadastro, versão do app e do modelo de sugestão). Ele é gravado uma vez e recebe um selo SHA-256 encadeado com o relatório anterior; a aba confere todos os selos e acusa qualquer alteração posterior. Correções da Caixa vão para um histórico separado, também selado e só quando o resultado novo passa na validação. Se a verificação encontrar qualquer alteração ou exclusão, ou se o arquivo não puder ser lido, o módulo entra em **somente leitura** e não grava nada por cima; cada versão íntegra fica copiada em `dados/posanalise_backup/` (as 20 últimas) para recuperação. As fontes são classificadas em: igual, mesmas dezenas em outra ordem (não é erro), conteúdo diferente (divergência real) e ainda sem publicar (atraso). Download em JSON. Fica em `dados/posanalise.json`.
- **Testes de integração:** `python testar_posanalise.py` (na pasta do app) roda 18 testes numa cópia temporária, sem tocar nos seus dados e sem internet: conferência, regra antes/depois do sorteio, cadeia de selos (exclusão, alteração, bloqueio, recuperação), validação, correções, fontes malformadas, arquivo ilegível e o SHA-256 do `estatistica.py` contra o marco de 05/12/2026.
- **Limites conhecidos:** o selo detecta alteração e exclusão, mas não impede a troca do arquivo inteiro por outro coerente (anote o código do último selo). Os relatórios selados na versão 2026-12-06.6 têm os metadados do selo fora do hash. Se a cópia de segurança falhar, a aba avisa.
- A Federal fica fora destas estatísticas (o bilhete não tem dezenas); a conferência dela está na aba Federal.

## Federal

A aba **Federal** tem:
- **Sugestão de bilhetes:** o botão sorteia 5 números ao acaso, entre 00001 e 83999 (faixa que existe em qualquer extração atual), para você procurar na lotérica. Cada bilhete concorre aos 5 prêmios. Na Federal todos os bilhetes têm a mesma chance e o prêmio não é dividido, então a sugestão não dá vantagem; é só para facilitar a escolha.
- **Cadastro:** número do bilhete, frações (1 a 10), concurso e quantas extrações repetir.
- **Conferência automática** a cada resultado: 1º ao 5º prêmio; milhar, centena e dezena de qualquer prêmio; aproximação anterior e posterior ao 1º; dezenas finais próximas à do 1º; unidade do 1º. Quando o bilhete se encaixa em mais de uma faixa, o app mostra a que paga mais no rateio e lista as outras. O valor mostrado é proporcional às suas frações. Também avisa "QUASE!" quando o bilhete tem só um algarismo diferente de um prêmio.
- Os bilhetes aparecem também na aba **Ao vivo** no dia do sorteio.

## Ao vivo

A aba **Ao vivo** mostra os sorteios do dia. A Caixa não publica bola por bola: o resultado aparece completo, alguns minutos depois do sorteio. Por isso a aba funciona assim:

- **Antes do horário:** contagem regressiva e botões para abrir a transmissão (canal da Caixa ou g1).
- **Durante o sorteio:** toque nas dezenas conforme saem na transmissão. Seus bilhetes são conferidos na hora ("2 acertos até agora · faltam 2 para premiar"). Essa conferência não é oficial. Ao mesmo tempo, o app consulta a Caixa a cada 30 segundos, pelo número do concurso (o endereço de "último resultado" da Caixa pode ficar preso em cache), a partir do horário do sorteio e por até 4 horas, só para as loterias que sorteiam naquele dia.
- **Quando a Caixa publica:** o app atualiza sozinho, as dezenas aparecem uma a uma na ordem em que saíram do globo (quando a fonte informa a ordem) e a conferência oficial substitui a sua, com aviso de prêmio, "QUASE!" e diferença entre as suas marcações e o oficial. O botão "Rever o sorteio" repete a animação.
- **Fontes não oficiais com 2 confirmações:** enquanto a Caixa não publica, o app também lê, a cada 45 segundos, páginas com endereço previsível por concurso (Valor Final, Olhar Digital, Mix Vale, Jovem Pan e Lance). Quando **duas fontes diferentes** trazem exatamente as mesmas dezenas, o resultado aparece como **NÃO OFICIAL**, e os bilhetes são conferidos. Se as fontes divergem, o app espera. Combinações iguais a concursos anteriores e listas de estatística ("mais sorteadas") são ignoradas. Quando a Caixa publica, o oficial substitui tudo. O cartão mostra o que cada fonte respondeu ("achou", "sem números ainda", "sem página", "números diferentes"), para você ver quais são rápidas.
- A aba ganha um ponto (● Ao vivo) no horário dos sorteios. O app precisa estar aberto. As marcações ficam em `dados/aovivo.json`.

## Estratégia

Ferramentas que **não aumentam a chance de acertar**. Elas ajudam a decidir quanto e como jogar.

- **Valor esperado do próximo concurso:** mostra quanto cada R$ 1 apostado devolve em média, considerando o prêmio estimado, a chance de dividir com outros ganhadores (calculada pela arrecadação do último concurso) e o prêmio médio das faixas menores nos últimos 20 concursos. Os preços das apostas são editáveis: confira os valores atuais na Caixa e corrija se precisar.
- **Popularidade:** cada sugestão e cada jogo em "Meus jogos" recebe um selo de popularidade baixa, média ou alta. Jogos populares (datas até 31, sequências, desenhos no volante, números do último sorteio) não têm menos chance de sair, mas têm mais chance de **dividir** o prêmio. O índice é heurístico, porque a Caixa não divulga como as apostas se distribuem.
- **Fechamento com garantia:** você escolhe um grupo de números e o app monta poucas apostas que garantem um prêmio mínimo se uma parte dos sorteados estiver no grupo. Exemplo: 12 números na Mega com garantia de quadra se 5 dos sorteados estiverem no grupo dão 19 apostas, contra 924 da aposta múltipla. A garantia é conferida caso a caso. Um botão cadastra todas as apostas em "Meus jogos". (Lotomania fica de fora, porque cada aposta já tem 50 números.)

- **Placar após os resultados:** compara os acertos e prêmios das sugestões e dos seus jogos com o que o acaso daria para apostas do mesmo tamanho, com um teste estatístico, além de mostrar o gasto e o retorno. Só contam registros feitos antes do sorteio. Os acertos e erros **não** alteram a estratégia, porque o resultado de um bilhete não informa nada sobre o próximo sorteio. O placar serve para você ver isso com os seus próprios números.
- **Calibração da popularidade pelo rateio:** a cada resultado, o app compara o número real de ganhadores de uma faixa com muitos ganhadores (Mega: quadra; Lotofácil: 11; Quina: duque; Timemania: 3; Dia de Sorte: 4; Lotomania: 15) com o número esperado se o público escolhesse ao acaso. A regressão mostra o que o público brasileiro realmente prefere ou evita, e o selo passa a mostrar "calibrada: 0,8× ganhadores" (20% menos gente dividindo). Para funcionar, precisa da arrecadação de cada concurso: use **"Completar dados"** na aba Estratégia, uma vez. A partir daí, cada concurso novo já chega completo.

Na aba **Resultados**, os concursos que acumularam mostram o valor acumulado. Em "Ver prêmios" aparecem a arrecadação, o valor acumulado para o próximo concurso, a estimativa e a reserva para o concurso especial. Para resultados antigos, esses valores são completados aos poucos nas próximas atualizações.

## Inteligência Estatística

Aba para **auditar se os sorteios se comportam como acaso**. Ela não serve para prever resultados: é separada das sugestões de jogos.

- **Modalidades:** Mega-Sena, Lotofácil, Quina, Timemania, Dia de Sorte, Lotomania e Loteria Federal. Na Federal, a análise usa só os **3 últimos algarismos** (posições 3, 4 e 5) dos 5 prêmios. A Caixa emite quantidades variáveis de bilhetes por extração (ex.: 84, 85, 92 e 96 mil) e sorteia de novo números acima da emissão, então o 1º e o 2º algarismos não são uniformes e ficam fora dos testes. A série da autocorrelação é a centena do 1º prêmio. A investigação aberta com o modelo antigo foi encerrada como "erro de modelo" (fica no histórico), e o painel da Federal mostra a tabela antes × depois. A análise antiga fica guardada em `dados/federal_modelo_antigo.json`.
- **Concursos ausentes:** o botão "Completar N ausentes" busca só os buracos da base, tenta duas vezes cada um e mostra o motivo dos que não vieram.
- **Janela rolante de até 1.000 concursos:** a análise usa todos os concursos guardados até chegar a 1.000 (10, 11, 12…). A partir daí, cada concurso novo entra e o mais antigo sai da análise. **Nada é apagado** do histórico.
- **Análise automática:** a cada concurso novo que o app baixa, a análise roda sozinha (10 mil simulações) e entra no histórico. Assim você acompanha a evolução.
- **Baixar histórico:** o botão baixa da Caixa até 1.000 concursos anteriores, para analisar um período grande logo de cara. Leva alguns minutos por modalidade, roda em segundo plano e não apaga nada.
- **Análise manual:** escolha o período (10, 50, 100, 250, 500, 1.000 ou completo), quantas simulações (10 mil, 100 mil ou 1 milhão), o tempo máximo e, se quiser, a semente. Com a mesma semente e o mesmo período, o resultado se repete exatamente.
- **Três motores independentes:** Qui-quadrado, Autocorrelação e Monte Carlo. Uma central cruza os resultados e classifica em: compatível com a aleatoriedade, evidência insuficiente, divergência entre os testes ou possível anormalidade a investigar.
- **9 gráficos:** frequência observada × teórica, evolução das médias, distribuição das simulações, mapa de calor, autocorrelação, evolução dos valores-p, comparação de tamanhos de amostra, intervalos de confiança e convergência. Cada um traz legenda, metodologia, período e número de observações.
- **Exportar para IA:** cada gráfico tem o botão **Baixar PNG**. A imagem sai com título, período, legenda e metodologia escritos nela. O botão **Pacote para IA (.zip)** gera um arquivo com: `LEIA_PRIMEIRO_relatorio.md` (todos os números do painel em texto, mais instruções para a IA), `analise_completa.json` (dados completos, investigações e histórico), `graficos/` (11 imagens PNG), `csv/` e `relatorio_visual.html` (abra no navegador e use Ctrl+P → Salvar como PDF se quiser um PDF). Envie o zip ou os arquivos de dentro dele para a IA.
- **Histórico e CSV:** clique numa linha do histórico para reabrir uma análise. Os botões de CSV exportam o resumo, os números ou o histórico completo; o arquivo abre no Excel.

**Velocidade:** com o pacote **numpy** instalado, 1.000 concursos × 10 mil simulações levam de 5 a 15 segundos. Sem ele, tudo funciona, só que mais devagar. Para instalar, abra o Prompt de Comando e rode `pip install numpy`. Se a análise passar do tempo máximo escolhido, ela para e informa quantas simulações conseguiu fazer.

### Metodologia (resumo)

- **Motor 01 · Qui-quadrado:** χ² = (U−1)/U · Σ(Oᵢ − E)² / (n·p·(1−p)), com p = K/U e gl = U−1. O fator corrige o fato de as dezenas de um concurso saírem sem reposição. O motor calcula o z de cada número, as correções de Bonferroni e de Benjamini-Hochberg (FDR) e o intervalo de confiança de Wilson a 95%. Também avisa quando a frequência esperada é menor que 5; nesse caso, vale mais o p do Monte Carlo.
- **Motor 02 · Autocorrelação:** calcula a autocorrelação (FAC) da soma das dezenas nos lags 1 a 20 e o teste de Ljung-Box, Q = n(n+2)·Σ rₖ²/(n−k). Compara a repetição de dezenas entre concursos seguidos com a distribuição hipergeométrica, mostra a evolução de r₁ em janelas móveis e compara as duas metades do período (z de Fisher).
- **Motor 03 · Monte Carlo:** gera séries do mesmo tamanho sob a hipótese de sorteio honesto, com semente registrada. O p empírico é (k+1)/(N+1), o intervalo de confiança do p é de Wilson e o p global é corrigido por Bonferroni.
- **Cruzamento:** um motor "rejeita o acaso" quando p < 0,05/3. Se nenhum rejeita, o resultado é compatível (ou evidência insuficiente, se n < 30 ou houver algum p < 0,05). Se só um rejeita, há divergência entre os testes. Se dois ou mais rejeitam, é uma possível anormalidade a investigar.
- **Limitações:** os testes detectam desvios, mas não os explicam nem preveem sorteios futuros. Em testes com dados aleatórios, cerca de 5% dão p < 0,05 por puro acaso, e por isso as correções existem. Mudanças de regra ou de equipamento ao longo do tempo podem afetar comparações longas.

Todas as fórmulas também aparecem no app, em "Metodologia e fórmulas", no fim da aba.

## Instalar (uma vez só)

1. Instale o **Python 3.8 ou mais novo**: https://www.python.org/downloads/
   No Windows, marque **"Add Python to PATH"** na primeira tela da instalação.
2. Descompacte o `loterias.zip` numa pasta fixa, por exemplo `Documentos\loterias`.
   Os arquivos precisam ficar juntos: `iniciar.bat`, `app.py`, `loterias.py`, `ui.html`, `intel.js`, `vivo.js`, `federal.js`, `posanalise.js`, `revisa.js`, `aovivo.py`, `posanalise.py`, `revisa.py`, `estatistica.py`, `inteligencia.py`, `estrategia.py` e este manual.

Não precisa instalar mais nada.

## Abrir

- **Windows:** dois cliques em `iniciar.bat`. O app abre no navegador, sem janela preta.
- **Mac/Linux:** abra o Terminal na pasta e rode `python3 app.py`.

O endereço é http://127.0.0.1:8765. Fechar a aba do navegador **não** fecha o app: ele continua atualizando em segundo plano. Para encerrar, clique em **Fechar app** (duas vezes, para confirmar).

**Dicas para o Windows:**
- Para ter um ícone na Área de Trabalho, clique com o botão direito em `iniciar.bat`, escolha "Enviar para" e depois "Área de trabalho (criar atalho)".
- Para abrir junto com o Windows, aperte `Windows + R`, digite `shell:startup` e coloque um atalho do `iniciar.bat` na pasta que abrir.

## Seus dados

Tudo fica em `dados/loterias.json`: resultados, seus jogos, sugestões e análises. Antes de gravar, o app guarda uma cópia em `loterias.json.bak`. Para levar tudo para outro computador, copie a pasta inteira.

Ele já vem com os 10 últimos concursos levantados em 04/12/2026 e com os 5 jogos que fizemos naquela conversa.

## Como ler a análise

- **normal (p acima de 0,05):** compatível com sorteio aleatório. É o esperado.
- **desvio forte (p abaixo de 0,01):** vale observar se continua nos próximos concursos. De vez em quando acontece por acaso.

Quando os sorteios são aleatórios, nenhum jogo tem mais chance que outro. A sugestão só é um jogo bem distribuído. Jogue só o que pode perder.

## Problemas comuns

- **"Sem conexão com a Caixa":** confira a internet. Às vezes o site da Caixa fica fora do ar, e o app tenta uma fonte alternativa. Os dados guardados continuam valendo, e na próxima atualização ele busca o que faltou.
- **Nada acontece ao abrir o `iniciar.bat`:** o app pode já estar aberto. Acesse http://127.0.0.1:8765 no navegador. Se não abrir, veja o arquivo `dados/app.log`.
- **Uso pelo terminal (opcional):** `python loterias.py` atualiza, confere e mostra tudo como texto.
