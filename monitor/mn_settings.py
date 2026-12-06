"""
mn_settings.py — Configurações centrais do Monitor de Mercado (fontes, termos e regras).
"""

# ── Feeds RSS ─────────────────────────────────────────────────────────────────

FEEDS = [
    {
        "url": "https://feeds.folha.uol.com.br/mercado/rss091.xml",
        "fonte": "Folha — Mercado",
    },
    {
        "url": "https://g1.globo.com/rss/g1/economia/",
        "fonte": "G1 — Economia",
    },
    {
        "url": "https://www.infomoney.com.br/feed/",
        "fonte": "InfoMoney",
    },
    {
        "url": "https://www.noticiasagricolas.com.br/rss/noticias.xml",
        "fonte": "Notícias Agrícolas",
    },
    {
        "url": "https://www.canaliagro.com.br/feed/",
        "fonte": "Canal iAgro",
    },
    {
        "url": "https://www.canalrural.com.br/feed/",
        "fonte": "Canal Rural",
    },
]

# ── Empresa e marcas monitoradas ──────────────────────────────────────────────
# Versão de portfólio: nenhuma empresa específica. Para monitorar uma empresa,
# preencha "nome" e "keywords"; as menções passam a ser marcadas como relevantes.

EMPRESA = {
    "nome": "",
    "keywords": [],
}

# Marcas do setor de máquinas e pulverização acompanhadas nas notícias.
MARCAS_MONITORADAS = {
    "Stihl":      ["stihl"],
    "Husqvarna":  ["husqvarna"],
    "John Deere": ["john deere"],
    "Stara":      ["stara"],
    "DJI":        ["dji agriculture", "drone dji"],
    "XAG":        ["xag"],
}

# ── Temas de interesse ────────────────────────────────────────────────────────

TEMAS = {
    "Agro / Safra": [
        "agro", "agricultura", "safra", "colheita", "plantio",
        "grãos", "soja", "milho", "algodão", "cana",
    ],
    "Pulverização": [
        "pulverizador", "pulverização", "defensivo agrícola",
        "agrotóxico", "fitossanitário", "sprayer",
    ],
    "Mercado / Exportação": [
        "exportação", "importação", "câmbio", "mercado externo",
        "balança comercial", "agronegócio",
    ],
    "Regulatório": [
        "anvisa", "mapa", "registro", "legislação", "norma",
        "proibição", "regulamentação", "ibama",
    ],
    "Tecnologia": [
        "agricultura de precisão", "drone", "automação",
        "inteligência artificial", "telemetria", "iot",
    ],
    "Máquinas agrícolas": [
        "máquina agrícola", "máquinas agrícolas", "maquinário agrícola",
        "maquinários agrícolas", "equipamento agrícola", "equipamentos agrícolas",
        "implemento agrícola", "implementos agrícolas", "mecanização agrícola",
        "trator agrícola", "tratores agrícolas", "colheitadeira", "colheitadeiras",
        "plantadeira", "plantadeiras", "semeadora", "semeadoras", "pulverizador",
        "pulverizadores", "pulverização agrícola", "atomizador", "atomizadores",
        "drone agrícola", "drones agrícolas",
    ],
    "Clima": [
        "climático", "climática", "climáticos", "climáticas",
        "mudanças climáticas", "meteorologia", "meteorológico", "previsão do tempo",
        "inmet", "geada", "geadas", "estiagem", "seca", "secas", "veranico",
        "déficit hídrico", "chuva", "chuvas", "temporal", "tempestade", "granizo",
        "enchente", "enchentes", "inundação", "onda de calor", "frente fria",
        "el niño", "la niña",
    ],
}

# Fenômenos de tempo que, na mesma frase de um termo agrícola, tornam a notícia
# relevante (ex.: "a geada atingiu os cafezais"). "Clima" fica de fora porque é
# usado em sentido figurado ("clima de negócios").
PALAVRAS_CLIMA_LAVOURA = [
    "geada", "geadas", "estiagem", "seca", "secas", "veranico", "déficit hídrico",
    "chuva", "chuvas", "excesso de chuva", "temporal", "tempestade", "granizo",
    "enchente", "enchentes", "inundação", "onda de calor", "frente fria",
    "el niño", "la niña", "condições climáticas", "adversidades climáticas",
    "problemas climáticos", "quebra de safra",
]

# Áreas e pessoas do campo afetadas pelo tempo; complementam o contexto agrícola
# na regra "Clima e lavouras".
PALAVRAS_CAMPO_AFETADO = [
    "lavoura", "lavouras", "plantação", "plantações", "plantio", "plantios",
    "cafezal", "cafezais", "canavial", "canaviais", "pomar", "pomares",
    "laranjais", "pastagem", "pastagens", "safras", "produtor rural",
    "produtores rurais", "agricultor", "agricultores", "pecuarista", "pecuaristas",
]

# A notícia só é considerada relevante pelo tema quando conecta uma aplicação/
# máquina a um contexto agrícola. Menções à empresa ou às marcas monitoradas são
# relevantes por si só, para monitoramento do setor.
PALAVRAS_MAQUINAS_AGRICOLAS = [
    "máquina agrícola", "máquinas agrícolas", "maquinário agrícola",
    "maquinários agrícolas", "equipamento agrícola", "equipamentos agrícolas",
    "implemento agrícola", "implementos agrícolas", "mecanização agrícola",
    "trator agrícola", "tratores agrícolas", "colheitadeira", "colheitadeiras",
    "plantadeira", "plantadeiras", "semeadora", "semeadoras", "pulverizador",
    "pulverizadores", "pulverização", "atomizador", "atomizadores",
    "aplicação de defensivos", "agricultura de precisão", "telemetria agrícola",
    "drone agrícola", "drones agrícolas", "drone de pulverização",
    "drones de pulverização",
]

PALAVRAS_CONTEXTO_AGRICOLA = [
    "agricultura", "agrícola", "agrícolas", "agronegócio", "agropecuária", "lavoura",
    "safra", "plantio", "colheita", "soja", "milho", "cana", "algodão",
    "café", "citros", "frutas", "hortaliças", "trigo", "arroz",
    "defensivo agrícola", "plantadeira", "plantadeiras", "semeadora",
    "semeadoras", "colheitadeira", "colheitadeiras",
]

PALAVRAS_CULTURAS_AGRICOLAS = [
    "soja", "milho", "cana", "algodão", "café", "citros", "frutas",
    "hortaliças", "trigo", "arroz", "feijão", "cacau", "amendoim",
    "uva", "maçã", "laranja", "banana",
]

PALAVRAS_CICLO_AGRICOLA = [
    "safra", "produção", "produtividade", "colheita", "plantio",
    "rendimento", "estimativa", "perspectiva", "projeção", "cenário",
    "previsão",
]

VERSAO_CLASSIFICADOR_RELEVANCIA = "relevancia-contexto-v3"

# ── Backend de sentimento ─────────────────────────────────────────────────────

SENTIMENT_BACKEND = "regras"
VERSAO_CLASSIFICADOR_SENTIMENTO = "regras-agro-v6"
VERSAO_CLASSIFICADOR_SENTIMENTO_ES = "regras-agro-es-v2"

# ── Notícias da América Latina (Google News) ──────────────────────────────────

# Nome exibido → código do país e nome usado na busca em espanhol.
PAISES_LATAM = {
    "Argentina": {"codigo": "AR", "busca": "Argentina"},
    "Bolívia":   {"codigo": "BO", "busca": "Bolivia"},
    "Chile":     {"codigo": "CL", "busca": "Chile"},
    "Colômbia":  {"codigo": "CO", "busca": "Colombia"},
    "Equador":   {"codigo": "EC", "busca": "Ecuador"},
    "México":    {"codigo": "MX", "busca": "México"},
    "Paraguai":  {"codigo": "PY", "busca": "Paraguay"},
    "Peru":      {"codigo": "PE", "busca": "Perú"},
    "Uruguai":   {"codigo": "UY", "busca": "Uruguay"},
}

# Tema → termos de busca em espanhol (sintaxe do Google News).
TEMAS_LATAM = {
    "Agricultura": (
        '(agricultura OR agro OR agrícola OR cosecha OR siembra OR agroindustria '
        'OR "maquinaria agrícola" OR fumigación OR productores)'
    ),
    "Economia": (
        '(economía OR inflación OR "tipo de cambio" OR "tasa de interés" OR PIB '
        'OR exportaciones OR "banco central" OR aranceles)'
    ),
    # Exige também um termo do campo, para não trazer a previsão do tempo urbana.
    "Clima": (
        '(clima OR sequía OR lluvias OR heladas OR granizo OR inundaciones '
        'OR "El Niño" OR "La Niña" OR "ola de calor") '
        '(cultivos OR cosecha OR siembra OR productores OR agro OR agricultura OR agrícola)'
    ),
}

DIAS_NOTICIAS_LATAM = 7

# Termos no título que indicam o país da notícia (nome, gentílico, regiões,
# cidades e órgãos). Usados para atribuir cada notícia a um único país, já que
# a busca do Google devolve a mesma matéria para vários países.
# Nomes ambíguos entre países (ex.: Córdoba, Santiago, Colonia, Senasa) ficam de fora;
# "Río Negro" e "Santa Cruz" vão para o país em que são mais citados no agro.
GEO_PAISES_LATAM = {
    "Argentina": [
        "argentina", "argentino", "argentinos", "argentinas", "buenos aires",
        "santa fe", "entre ríos", "mendoza", "tucumán", "chaco", "neuquén",
        "río negro", "la pampa", "santiago del estero",
        "chubut", "jujuy", "formosa", "catamarca", "rosario", "bahía blanca",
        "bcra", "inta", "milei", "rosarino", "santafesino", "bonaerense",
        "cordobés", "cordobeses", "pampeano", "sanjuanino", "rionegrino",
    ],
    "Bolívia": [
        "bolivia", "boliviano", "bolivianos", "boliviana", "bolivianas",
        "santa cruz", "cruceño", "cruceños", "cochabamba", "beni", "tarija",
        "chuquisaca", "oruro", "pando", "anapo", "cao bolivia",
    ],
    "Chile": [
        "chile", "chileno", "chilenos", "chilena", "chilenas", "valparaíso", "biobío",
        "maule", "ñuble", "o'higgins", "araucanía", "coquimbo",
        "atacama", "indap", "odepa",
    ],
    "Colômbia": [
        "colombia", "colombiano", "colombianos", "colombiana", "colombianas",
        "bogotá", "medellín", "antioquia", "valle del cauca", "cundinamarca",
        "tolima", "huila", "boyacá", "nariño", "fedegán", "fedepapa",
        "federación nacional de cafeteros", "minagricultura",
    ],
    "Equador": [
        "ecuador", "ecuatoriano", "ecuatorianos", "ecuatoriana", "ecuatorianas",
        "quito", "guayaquil", "guayas", "manabí", "pichincha",
        "esmeraldas", "agrocalidad", "noboa",
    ],
    "México": [
        "méxico", "mexicano", "mexicanos", "mexicana", "mexicanas", "cdmx",
        "jalisco", "sinaloa", "sonora", "chihuahua", "michoacán", "veracruz",
        "tamaulipas", "tamaulipeco", "guanajuato", "baja california", "nuevo león",
        "chiapas", "oaxaca", "puebla", "yucatán", "zacatecas", "durango", "coahuila",
        "morelos", "querétaro", "san luis potosí", "banxico", "sader", "sheinbaum",
    ],
    "Paraguai": [
        "paraguay", "paraguayo", "paraguayos", "paraguaya", "paraguayas",
        "asunción", "alto paraná", "itapúa", "canindeyú", "caaguazú", "capeco",
        "senave",
    ],
    "Peru": [
        "perú", "peruano", "peruanos", "peruana", "peruanas", "lima", "arequipa",
        "piura", "lambayeque", "cusco", "junín", "cajamarca",
        "midagri", "senamhi",
    ],
    "Uruguai": [
        "uruguay", "uruguayo", "uruguayos", "uruguaya", "uruguayas", "montevideo",
        "paysandú", "soriano", "tacuarembó", "canelones", "coloniense",
        "mgap", "inia uruguay",
    ],
}

# Países fora da lista: uma notícia que só cita estes é descartada.
GEO_OUTROS_PAISES = [
    "brasil", "brasileño", "brasileños", "brasileña", "españa", "estados unidos",
    "ee.uu", "eeuu", "venezuela", "venezolano", "guatemala", "honduras",
    "el salvador", "nicaragua", "costa rica", "panamá", "cuba", "república dominicana",
    "china", "india", "rusia", "ucrania", "francia", "italia", "alemania",
    "canadá", "japón", "turquía", "vietnam",
]

# Termos em espanhol que tornam a notícia de interesse direto para o setor de
# máquinas e pulverização (além de menções às marcas monitoradas).
PALAVRAS_INTERESSE_LATAM = [
    "maquinaria agrícola", "maquinarias agrícolas", "máquinas agrícolas",
    "pulverizadora", "pulverizadoras", "pulverizador", "pulverizadores",
    "pulverización", "fumigadora", "fumigadoras", "fumigación", "aspersora",
    "aspersoras", "mochila fumigadora", "dron agrícola", "drones agrícolas",
    "drones de fumigación", "agricultura de precisión", "agroquímicos",
    "fitosanitarios", "plaguicidas", "protección de cultivos", "tractor",
    "tractores", "cosechadora", "cosechadoras", "sembradora", "sembradoras",
]

# ── Clima (Open-Meteo) ────────────────────────────────────────────────────────

# Cidades-polo acompanhadas na página de clima.
CIDADES_CLIMA = [
    {"nome": "Ribeirão Preto (SP)",        "lat": -21.1775, "lon": -47.8103},
    {"nome": "Sorriso (MT)",               "lat": -12.5425, "lon": -55.7211},
    {"nome": "Rio Verde (GO)",             "lat": -17.7923, "lon": -50.9192},
    {"nome": "Cascavel (PR)",              "lat": -24.9555, "lon": -53.4552},
    {"nome": "Luís Eduardo Magalhães (BA)", "lat": -12.0961, "lon": -45.7866},
    {"nome": "Passo Fundo (RS)",           "lat": -28.2628, "lon": -52.4064},
]

# Condições para considerar uma hora favorável à pulverização.
CRITERIOS_PULVERIZACAO = {
    "vento_min_kmh": 3,          # abaixo disso há risco de inversão térmica
    "vento_max_kmh": 10,         # acima disso há risco de deriva
    "rajada_max_kmh": 20,
    "temperatura_max_c": 30,
    "umidade_min_pct": 50,
    "prob_chuva_max_pct": 40,
    "horas_sem_chuva_apos": 2,   # a hora atual e as N seguintes devem ficar secas
    "hora_inicio": 5,            # janela de trabalho considerada (inclusive)
    "hora_fim": 20,
}

# ── Comércio exterior (Comex Stat / MDIC) ─────────────────────────────────────

# NCM 8424.41.00 — Pulverizadores portáteis, para agricultura ou horticultura.
# Inclui costais (manuais e motorizados) e pulverizadores pequenos de mão.
NCM_COSTAIS = "84244100"
COMEX_ANO_INICIO = 2019
# Peso médio a partir do qual o fluxo tem perfil de costal (um costal vazio pesa
# cerca de 4 a 6 kg; borrifadores pequenos ficam abaixo de 1 kg).
PESO_MIN_PERFIL_COSTAL_KG = 2.0

# ── Custo de transporte (ANP + Comex Stat) ────────────────────────────────────
DIESEL_ANO_INICIO = 2019
# Estados com maior peso no agro, destacados no gráfico de diesel por UF.
UFS_AGRO = ["MT", "GO", "MS", "PR", "RS", "SP", "MG", "BA", "MA", "TO", "PI"]

# ── Mercados da América Latina (UN Comtrade) ──────────────────────────────────

# HS 8424.41 — mesmo produto do NCM 8424.41.00, na classificação internacional.
HS_COSTAIS = "842441"
COMTRADE_ANO_INICIO = 2019
# Países que informam importações ao Comtrade → código M49 da ONU.
COMTRADE_PAISES = {
    "Argentina": 32, "Bolívia": 68, "Chile": 152, "Colômbia": 170,
    "Costa Rica": 188, "República Dominicana": 214, "Equador": 218,
    "El Salvador": 222, "Guatemala": 320, "Honduras": 340, "México": 484,
    "Nicarágua": 558, "Panamá": 591, "Paraguai": 600, "Peru": 604, "Uruguai": 858,
}
# Perfil de costal por origem: preço médio ≥ US$ 10 por unidade ou ≥ 2 kg por unidade.
VALOR_MIN_PERFIL_COSTAL_USD = 10.0

# ── Radar de lançamentos (Google News) ────────────────────────────────────────
RADAR_DIAS = 180

# Buscas por idioma/edição do Google News. As marcas entram em buscas próprias.
RADAR_BUSCAS = {
    "pt": {
        "edicoes": ["BR"],
        "consultas": [
            'pulverizador costal',
            'costal (bateria OR elétrico OR lítio OR recarregável)',
            '(pulverizador OR pulverizadores) (bateria OR elétrico OR lítio OR recarregável)',
            '(fertilizador OR adubadora OR atomizador) costal',
            '(lança OR lançamento OR apresenta OR novo OR nova) pulverizador',
            '(Agrishow OR Hortitec OR Expointer OR "Show Rural" OR Fenasucro) pulverizador',
        ],
        "termo_marcas": "pulverizador",
    },
    "es": {
        "edicoes": ["MX", "CO", "PE", "AR"],
        "consultas": [
            '("mochila fumigadora" OR "fumigadora de mochila" OR "bomba de espalda" '
            'OR "aspersora de mochila" OR "pulverizador de mochila" OR "mochila pulverizadora" '
            'OR "mochilas pulverizadoras")',
            '(fumigadora OR aspersora OR pulverizadora) (batería OR eléctrica OR recargable)',
            '(lanza OR lanzamiento OR presenta OR nueva) (pulverizadora OR pulverizador OR fumigadora)',
        ],
        "termo_marcas": "(pulverizador OR pulverizadora OR fumigadora OR aspersora)",
    },
    # Em inglês aparecem os lançamentos globais (EUA, Europa, Índia) e estudos de mercado.
    "en": {
        "edicoes": ["US", "IN"],
        "consultas": [
            '("backpack sprayer" OR "knapsack sprayer")',
            '("backpack sprayer" OR "knapsack sprayer" OR sprayer) (battery OR electric OR cordless OR lithium)',
            '(launches OR unveils OR introduces) (sprayer OR sprayers) (farm OR crop OR agriculture OR garden)',
            '("sprayer market" OR "sprayers market") (battery OR backpack OR knapsack OR agricultural)',
        ],
        "termo_marcas": '("backpack sprayer" OR "knapsack sprayer" OR sprayer)',
    },
}

# Marcas acompanhadas (nome exibido → termos no título).
RADAR_MARCAS = {
    "Guarany": ["guarany"],
    "Brudden": ["brudden"],
    "Kawashima": ["kawashima"],
    "Vonder": ["vonder"],
    "Tramontina": ["tramontina"],
    "Branco": ["branco motores", "branco"],
    "Toyama": ["toyama"],
    "Stihl": ["stihl"],
    "Husqvarna": ["husqvarna"],
    "Matabi": ["matabi"],
    "Goizper": ["goizper"],
    "Solo": ["solo sprayer", "solo kleinmotoren"],
    "Swissmex": ["swissmex"],
    "Truper": ["truper"],
    "Royal Condor": ["royal condor"],
    "DJI": ["dji"],
    "XAG": ["xag"],
    # Grande porte (autopropelidos, barras, atomizadores)
    "John Deere": ["john deere"],
    "Stara": ["stara"],
    "Valtra": ["valtra"],
    "Kuhn": ["kuhn"],
    "Amazone": ["amazone"],
    "Baldan": ["baldan"],
    "Metalfor": ["metalfor"],
    "Pla": ["pla pulverizadoras", "pulverizadoras pla"],
    "Caimán": ["caimán"],
    "Case IH": ["case ih"],
    "Massey Ferguson": ["massey ferguson"],
    "Agrifac": ["agrifac"],
    # Mercado norte-americano e ferramentas a bateria
    "Chapin": ["chapin"],
    "Field King": ["field king"],
    "Greenworks": ["greenworks"],
    "Ryobi": ["ryobi"],
    "Makita": ["makita"],
    "DeWalt": ["dewalt"],
}

# O título precisa citar um pulverizador; os termos de ruído descartam acidentes
# com aviões agrícolas, notícias policiais etc.
RADAR_TERMOS_PRODUTO = [
    "pulverizador", "pulverizadores", "pulverizadora", "pulverizadoras", "pulverização",
    "fumigadora", "fumigadoras", "aspersora", "aspersoras", "bomba de espalda",
    "costal", "costais", "atomizador", "atomizadores", "fertilizador costal",
    "sprayer", "sprayers",
]
RADAR_TERMOS_RUIDO = [
    "avioneta", "avião", "aviao", "aeronave", "piloto", "helicóptero", "morre", "morreu",
    "muere", "murió", "muerte", "accidente", "acidente", "policía", "polícia",
    "allanamiento", "robo", "roubo", "paritaria", "salario", "salário", "detengo",
    "intoxicação", "intoxicación", "denuncia", "mopa", "limpeza", "limpieza",
    "lidl", "aldi", "lluvia artificial", "plaza", "cabelo", "cabello",
    "remo", "olímpico", "olímpica",
    # anúncios de máquinas usadas
    "usada", "usado", "usadas", "usados", "seminovo", "seminova", "mod", "vendo",
    # inglês
    "paint", "painting", "graffiti", "mop", "mops", "hydrant", "hair", "pepper",
    "explosion", "used", "for sale", "top 5", "top 10", "how to", "auction", "fire",
    "power line", "leilão", "subasta",
]

RADAR_SEGMENTOS = {
    "Costal": ["costal", "costais", "mochila", "mochilas", "de espalda", "portátil",
               "portáteis", "portatil", "manual", "manuais", "backpack", "knapsack",
               "handheld", "pump sprayer"],
    "Drone": ["drone", "drones", "dron", "drones agrícolas", "uav"],
    "Grande porte": ["autopropelido", "autopropelidos", "autopropelida", "autopropulsado",
                     "autopropulsada", "autopropulsadas", "autopropulsados", "autônomo",
                     "autonomo", "barra", "tratorizado", "de arrasto", "uniport",
                     "atomizador", "atomizadores", "turbo", "self-propelled", "boom sprayer",
                     "trailed", "autonomous"],
}
RADAR_TERMOS_BATERIA = [
    "bateria", "baterias", "batería", "baterías", "elétrico", "elétrica", "elétricos",
    "eléctrico", "eléctrica", "eléctricos", "lítio", "litio", "recarregável",
    "recarregáveis", "recargable", "recargables", "sem fio", "inalámbrica",
    "battery", "battery-powered", "batteries", "cordless", "electric", "lithium", "li-ion",
    "hybrid", "híbrido", "híbrida", "hibrido",
]
RADAR_TERMOS_COMBUSTAO = ["motorizado", "motorizada", "gasolina", "a combustão", "2 tempos", "motomochila",
                          "gas-powered", "petrol", "gasoline"]
RADAR_TERMOS_LANCAMENTO = [
    "lança", "lançou", "lançamento", "lançamentos", "apresenta", "apresentou", "estreia",
    "chega ao mercado", "novo", "nova", "novos", "novas", "amplia portfólio", "nova linha",
    "lanza", "lanzó", "lanzamiento", "lanzamientos", "presenta", "presentó", "nuevo",
    "nueva", "nuevos", "nuevas", "llega", "estrena",
    "launch", "launches", "launched", "unveils", "unveiled", "introduces", "introduced",
    "debuts", "new", "announces", "industry-first",
]
# Estudos e projeções de mercado (sinal de tamanho e ritmo da tendência).
RADAR_TERMOS_ESTUDO = [
    "market to reach", "market size", "market share", "cagr", "mercado deve", "tamaño del mercado",
]
# Fontes que só trazem vídeos ou listas de afiliados.
RADAR_FONTES_IGNORADAS = ["youtube", "pixelfy.me"]

# ── Resumo executivo (regras dos alertas) ─────────────────────────────────────
# Destinos: só entram nos alertas os que somaram ao menos este valor em uma das janelas.
ALERTA_DESTINO_MIN_USD = 1_000_000
ALERTA_VARIACAO_PCT = 30            # queda/alta de exportação (12 meses) que gera alerta
ALERTA_PERDA_FATIA_PP = 10          # perda de fatia do Brasil (pontos) que gera alerta
ALERTA_ANOS_COMPARACAO_FATIA = 3    # compara a fatia com N anos antes
ESPACO_MERCADO_MIN_USD = 2_000_000  # mercado mínimo para ser oportunidade
ESPACO_FATIA_BRASIL_MAX = 20        # fatia do Brasil abaixo da qual há espaço
ALERTA_IMPORT_COSTAL_UNIDADES = 30_000  # unidades/12 meses importadas com perfil de costal
PRECO_CHINA_PEQUENOS_USD = 10       # abaixo disso, a China vende sobretudo borrifadores pequenos

# ── Cache ─────────────────────────────────────────────────────────────────────

CACHE_TTL_FEEDS     = 600
CACHE_TTL_SENTIMENT = 3600
CACHE_TTL_CLIMA     = 1800
CACHE_TTL_TENDENCIA = 10800  # o conjunto do GFS é atualizado a cada 6 horas
CACHE_TTL_COMEX     = 43200  # o Comex Stat publica dados mensais
CACHE_TTL_COMTRADE  = 86400  # dados anuais, revisados com pouca frequência
# Tempo máximo (s) para abrir a conexão com cada fonte. Fontes do governo costumam
# recusar acessos do exterior (onde fica o servidor do Streamlit Cloud); com um
# limite curto o painel passa logo para o snapshot em vez de ficar esperando.
CONEXAO_S = 6
