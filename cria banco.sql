-- MARK: - Tabelas -

CREATE TABLE IF NOT EXISTS planeta_constelacao (
    nome          TEXT PRIMARY KEY,
    numero_orbita INTEGER -- 1..8 para os planetas (enviado ao arduino), NULL para o resto
);


CREATE TABLE IF NOT EXISTS triggers (
    nome_planeta_constelacao TEXT NOT NULL REFERENCES planeta_constelacao(nome),
    "trigger"                TEXT PRIMARY KEY
);


-- MARK: - Planetas e constelações -

INSERT OR IGNORE INTO planeta_constelacao (nome, numero_orbita) VALUES
    ('mercurio', 1),
    ('venus', 2),
    ('terra', 3),
    ('marte', 4),
    ('jupiter', 5),
    ('saturno', 6),
    ('urano', 7),
    ('netuno', 8),
    ('sistema solar', NULL),
    -- Órbitas: o nome é o número enviado ao arduino (ordem do sistema solar)
    ('1', NULL), ('2', NULL), ('3', NULL), ('4', NULL),
    ('5', NULL), ('6', NULL), ('7', NULL), ('8', NULL),
    -- Alvo especial: vira o número da órbita do último planeta citado (resolvido no main.py)
    ('orbita anterior', NULL);


-- MARK: - Triggers -

INSERT OR IGNORE INTO triggers (nome_planeta_constelacao, "trigger") VALUES
    ('mercurio', 'mercúrio'),
    ('mercurio', 'mercuriano'),
    ('mercurio', 'mercuriana'),
    ('mercurio', 'mercurianos'),
    ('mercurio', 'mercurianas'),
    ('mercurio', 'planeta mercúrio'),
    ('mercurio', 'planeta mais próximo do sol'),
    ('venus', 'vênus'),
    ('venus', 'venusiano'),
    ('venus', 'venusiana'),
    ('venus', 'venusianos'),
    ('venus', 'venusianas'),
    ('venus', 'planeta vênus'),
    ('venus', 'estrela d''alva'),
    ('venus', 'estrela dalva'),
    ('venus', 'estrela da manhã'),
    ('venus', 'planeta mais quente'),
    ('terra', 'planeta terra'),
    ('terra', 'nosso planeta'),
    ('terra', 'nosso mundo'),
    ('terra', 'terráqueo'),
    ('terra', 'terráquea'),
    ('terra', 'terráqueos'),
    ('terra', 'terráqueas'),
    ('terra', 'terra'),
    ('marte', 'marte'),
    ('marte', 'marciano'),
    ('marte', 'marciana'),
    ('marte', 'marcianos'),
    ('marte', 'marcianas'),
    ('marte', 'planeta marte'),
    ('marte', 'planeta vermelho'),
    ('marte', 'fobos'),
    ('marte', 'phobos'),
    ('marte', 'monte olimpo'),
    ('jupiter', 'júpiter'),
    ('jupiter', 'joviano'),
    ('jupiter', 'joviana'),
    ('jupiter', 'jovianos'),
    ('jupiter', 'jovianas'),
    ('jupiter', 'planeta júpiter'),
    ('jupiter', 'maior planeta'),
    ('saturno', 'saturno'),
    ('saturno', 'saturniano'),
    ('saturno', 'saturniana'),
    ('saturno', 'saturnianos'),
    ('saturno', 'saturnianas'),
    ('saturno', 'planeta saturno'),
    ('saturno', 'anéis de saturno'),
    ('saturno', 'planeta dos anéis'),
    ('urano', 'urano'),
    ('urano', 'uraniano'),
    ('urano', 'uraniana'),
    ('urano', 'uranianos'),
    ('urano', 'uranianas'),
    ('urano', 'planeta urano'),
    ('netuno', 'netuno'),
    ('netuno', 'netuniano'),
    ('netuno', 'netuniana'),
    ('netuno', 'netunianos'),
    ('netuno', 'netunianas'),
    ('netuno', 'planeta netuno'),
    ('netuno', 'planeta mais distante'),
    ('sistema solar', 'sistema solar'),
    ('fenix', 'fênix'),
    ('pegaso', 'pégaso'),
    ('pegaso', 'pegasus'),
    ('orion', 'orion'),

    -- Órbitas: como são mais longos, têm prioridade sobre o nome do planeta sozinho
    -- ("órbita de marte" envia "4", e não "marte").
    ('1', 'órbita de mercúrio'),
    ('1', 'órbita do planeta mercúrio'),
    ('2', 'órbita de vênus'),
    ('2', 'órbita do planeta vênus'),
    ('3', 'órbita da terra'),
    ('3', 'órbita do planeta terra'),
    ('3', 'órbita terrestre'),
    ('4', 'órbita de marte'),
    ('4', 'órbita do planeta marte'),
    ('4', 'órbita marciana'),
    ('5', 'órbita de júpiter'),
    ('5', 'órbita do planeta júpiter'),
    ('6', 'órbita de saturno'),
    ('6', 'órbita do planeta saturno'),
    ('7', 'órbita de urano'),
    ('7', 'órbita do planeta urano'),
    ('8', 'órbita de netuno'),
    ('8', 'órbita do planeta netuno'),

    -- "Marte é vermelho e sua órbita..." -> número da órbita do último planeta citado.
    -- Sempre com "sua", "dele", "essa"... para não confundir com o verbo ("Marte orbita o Sol").
    ('orbita anterior', 'sua órbita'),
    ('orbita anterior', 'órbita dele'),
    ('orbita anterior', 'órbita dela'),
    ('orbita anterior', 'essa órbita'),
    ('orbita anterior', 'esta órbita'),
    ('orbita anterior', 'órbita desse planeta'),
    ('orbita anterior', 'órbita deste planeta');
    
