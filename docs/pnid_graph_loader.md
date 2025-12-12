# 📊 PnIDGraphLoader - Documentação Completa

## Visão Geral

O `PnIDGraphLoader` é uma classe responsável por converter modelos DEXPI (Digital Engineering eXchange for Process Industry) em grafos NetworkX para representação de diagramas P&ID (Piping and Instrumentation Diagram).

### Características Principais

- **Pipes como Nós**: Diferente de outras implementações, os segmentos de tubulação (pipes) são representados como **nós**, não como arestas
- **Grafo Direcionado**: Utiliza `nx.DiGraph` para representar relações direcionadas
- **Posições Reais**: Extrai coordenadas (x, y) dos objetos DEXPI para visualização fiel ao P&ID original
- **Múltiplos Tipos de Conexões**: Suporta conexões físicas, de controle, sinal e propriedade

---

## 🏗️ Arquitetura do Grafo

### Padrão de Representação

```
[Equipment] -|has_nozzle|-> [Nozzle] <-|connects_to|- [Pipe] -|contains_component|-> [Valve]
                                                         |
                                                    [connects_to]
                                                         |
                                                         v
                                                    [Equipment2]
```

### Fluxo de Processamento

```mermaid
graph TD
    A[dexpi_to_graph] --> B[parse_equipment_as_nodes]
    B --> C[parse_pipes_as_nodes]
    C --> D[parse_piping_components_as_nodes]
    D --> E[parse_instrumentation_as_nodes]
    E --> F[create_piping_connections]
    F --> G[create_instrumentation_connections]
    G --> H[DiGraph Completo]
```

---

## 📦 Tipos de Nós (Nodes)

### Tabela de Tipos de Nós

| `node_type` | Descrição | Classe DEXPI Base | Cor Padrão |
|-------------|-----------|-------------------|------------|
| `equipment` | Equipamentos de processo (vasos, bombas, trocadores) | `equipment.NozzleOwner` | 🟢 Verde |
| `nozzle` | Bocais de conexão em equipamentos | `equipment.Nozzle` | 🟢 Verde Claro |
| `pipe` | Segmentos de tubulação | `piping.PipingNetworkSegment` | 🔴 Vermelho |
| `piping_component` | Componentes inline (válvulas, tees, redutores) | `piping.PipingNetworkSegmentItem` | 🟠 Laranja |
| `instrumentation` | Funções de instrumentação | `instrumentation.ProcessInstrumentationFunction` | 🔵 Azul |
| `signal_connector` | Conectores de sinal off-page | `instrumentation.SignalOffPageConnector` | 🔵 Azul Claro |
| `actuator` | Atuadores controlados | `instrumentation.ControlledActuator` | 🟣 Roxo |
| `positioner` | Posicionadores | `instrumentation.Positioner` | 🟣 Violeta |

### Estrutura de um Nó

Cada nó no grafo possui os seguintes atributos base:

```python
{
    # Identificação
    "dexpi_class": "CentrifugalPump",  # Nome da classe DEXPI
    "node_type": "equipment",           # Tipo do nó para categorização
    
    # Tag/Nome (se disponível)
    "tagName": "P-4713",               # Tag principal
    "subTagName": "N-1",               # Sub-tag (para nozzles)
    "line_number": "PL-001",           # Número da linha (para pipes)
    
    # Posição no P&ID
    "x": 150.5,                        # Coordenada X
    "y": 200.3,                        # Coordenada Y
    "pos": (150.5, 200.3),             # Tupla para NetworkX
    
    # Atributos específicos da classe DEXPI
    # (variam conforme o tipo de equipamento)
    "tagNamePrefix": "P",
    "tagNameSequenceNumber": "4713",
    "designPressureHead": {...},
    # ...
}
```

### Métodos de Parsing de Nós

#### `parse_equipment_as_nodes()`

Processa todos os equipamentos (`TaggedPlantItems`) que são `NozzleOwner`:

```python
# Equipamentos suportados incluem:
- CentrifugalPump
- Vessel
- HeatExchanger
- Compressor
- Column
- Tank
- Reactor
# ... e outros
```

**Processamento:**
1. Adiciona equipamento como nó (`node_type="equipment"`)
2. Para cada nozzle do equipamento:
   - Adiciona nozzle como nó separado (`node_type="nozzle"`)
   - Cria aresta `has_nozzle` entre equipamento e nozzle

#### `parse_pipes_as_nodes()`

Processa todos os segmentos de tubulação:

```python
# Atributos específicos de pipes:
pipe_attributes = {
    "dexpi_class": "PipeSegment",
    "node_type": "pipe",
    "line_number": "PL-001-A",  # Extraído de LineNumberAssignmentClass
}
```

#### `parse_piping_components_as_nodes()`

Processa componentes dentro dos segmentos de tubulação:

```python
# Componentes suportados:
- GlobeValve, BallValve, GateValve, CheckValve
- PipeTee, PipeReducer, PipeElbow
- Flange, Strainer, Filter
# ... e outros PipingNetworkSegmentItem
```

#### `parse_instrumentation_as_nodes()`

Processa instrumentação e sistemas de atuação:

```python
# Tipos de instrumentação:
- ProcessInstrumentationFunction
- SignalOffPageConnector
- ControlledActuator
- Positioner
```

---

## 🔗 Tipos de Arestas (Edges)

### Tabela de Tipos de Conexão

| `connection_type` | `dexpi_class` | Source | Target | Descrição |
|-------------------|---------------|--------|--------|-----------|
| `ownership` | `has_nozzle` | Equipment | Nozzle | Equipamento possui bocal |
| `containment` | `contains_component` | Pipe | PipingComponent | Pipe contém componente inline |
| `physical` | `connects_to` | Pipe | Nozzle/Equipment | Conexão física de tubulação |
| `branch` | `branches_to` | PipeTee | Pipe | Derivação de Tee para outro pipe |
| `branch` | `flows_into` | Pipe | PipeTee | Fluxo entrando em Tee |
| `control` | `controls` | Actuator | Valve | Atuador controla válvula |
| `control` | `positions` | Positioner | Valve | Posicionador regula válvula |
| `signal` | `sends_signal` | Source | Target | Fluxo de sinal de instrumentação |

### Estrutura de uma Aresta

```python
{
    "dexpi_class": "has_nozzle",       # Tipo da conexão
    "connection_type": "ownership",     # Categoria da conexão
    
    # Atributos específicos por tipo:
    "direction": "from_pipe",           # Para conexões físicas
    "branch_type": "tee_branch",        # Para conexões de Tee
    "signal_type": "ElectricalSignal",  # Para conexões de sinal
}
```

### Métodos de Criação de Conexões

#### `create_piping_connections()`

```python
# 1. Conecta pipe aos seus componentes
for component in piping_network_segment.items:
    add_connection_edge(pipe, component, "contains_component", 
                       {"connection_type": "containment"})

# 2. Tratamento especial para PipeTee
if "Tee" in component.__class__.__name__:
    # Conecta Tee aos pipes derivados
    add_connection_edge(tee, other_pipe, "branches_to",
                       {"connection_type": "branch", "branch_type": "tee_branch"})

# 3. Conecta pipe aos nozzles/equipamentos
for connection in segment.connections:
    if source_item:  # Nozzle ou equipamento de origem
        add_connection_edge(pipe, source_item, "connects_to",
                           {"connection_type": "physical", "direction": "from_pipe"})
    if target_item:  # Nozzle ou equipamento de destino
        add_connection_edge(pipe, target_item, "connects_to",
                           {"connection_type": "physical", "direction": "to_pipe"})
```

#### `create_instrumentation_connections()`

```python
# 1. Conecta atuadores a válvulas
for actuating_system in actuating_systems:
    valve = actuating_system.operatedValveReference.valve
    actuator = actuating_system.controlledActuator
    positioner = actuating_system.positioner
    
    add_connection_edge(actuator, valve, "controls", 
                       {"connection_type": "control"})
    add_connection_edge(positioner, valve, "positions", 
                       {"connection_type": "control"})

# 2. Conecta sinais de instrumentação
for signal_function in signalConveyingFunctions:
    add_connection_edge(source, target, "sends_signal",
                       {"connection_type": "signal", 
                        "signal_type": signal_function.__class__.__name__})
```

---

## 🏷️ Sistema de Labels e Propriedades

### Criação de Labels para Nós

O método `add_node()` cria labels automaticamente:

```python
def add_node(self, obj: DexpiBaseModel, node_type: str = "unknown"):
    attributes = get_data_attributes(obj)       # Extrai todos os atributos DEXPI
    attributes["dexpi_class"] = obj.__class__.__name__  # Nome da classe
    attributes["node_type"] = node_type         # Tipo de categorização
    
    # Extrai posição real do P&ID
    x, y = self.extract_position(obj)
    if x is not None and y is not None:
        attributes["x"] = x
        attributes["y"] = y
        attributes["pos"] = (x, y)
    
    self.plant_graph.add_node(obj.id, **attributes)
```

### Hierarquia de Prioridade para IDs Amigáveis

Quando ingerido no Neo4j ou exibido:

```python
# Ordem de prioridade para identificação:
1. tagName       # "P-4713" - Tag principal do equipamento
2. subTagName    # "N-1" - Sub-tag (nozzles)
3. line_number   # "PL-001" - Número da linha (pipes)
4. id[:8]        # "230e36d3" - 8 primeiros caracteres do UUID
```

### Criação de Labels para Arestas

O método `add_connection_edge()` padroniza as arestas:

```python
def add_connection_edge(self, source, target, connection_type, attributes=None):
    if attributes is None:
        attributes = {}
    
    attributes["dexpi_class"] = connection_type      # Tipo da conexão
    attributes["connection_type"] = connection_type  # Duplicado para compatibilidade
    
    self.plant_graph.add_edge(source.id, target.id, **attributes)
```

---

## 📍 Extração de Posições

### Método `extract_position()`

Tenta extrair coordenadas (x, y) de várias fontes:

```python
# Ordem de tentativa:
1. presentationInformation.coordinate
2. presentationInformation.position
3. presentationInformation.coordinates[0]
4. obj.location
5. obj.x, obj.y (atributos diretos)

# Casos especiais:
- Nozzles: posição do equipamento pai + offset baseado em hash
- Pipes: posição média de sourceItem e targetItem das conexões
```

### Posicionamento Automático

Para nós sem posição definida no XML:

```python
def get_graph_positions(self):
    # 1. Coletar posições reais
    for node_id, node_data in nodes:
        if 'x' in node_data and 'y' in node_data:
            positions[node_id] = (x, y)
    
    # 2. Para nós sem posição, posicionar na margem
    if nodes_without_position:
        for i, node_id in enumerate(nodes_without_position):
            x = max_x + margin + (i % 5) * 50
            y = min_y + (i // 5) * 50
            positions[node_id] = (x, y)
```

---

## 🎨 Visualização

### Cores por Tipo de Nó

```python
color_mapping = {
    "equipment": "green",        # 🟢
    "nozzle": "lightgreen",      # 🟢
    "pipe": "red",               # 🔴
    "piping_component": "orange", # 🟠
    "instrumentation": "blue",    # 🔵
    "signal_connector": "lightblue", # 🔵
    "actuator": "purple",        # 🟣
    "positioner": "violet",      # 🟣
    "unknown": "gray"            # ⚪
}
```

### Métodos de Visualização

- `draw_process_plotly()`: Gera figura interativa com Plotly
- `draw_process_matplotlib()`: Gera figura estática com Matplotlib

---

## 📊 Exemplo de Grafo Resultante

### Exemplo de Nó (Equipment)

```python
('230e36d3-0420-4132-b399-dc550de5e696', {
    'tagName': 'P-4713',
    'tagNamePrefix': 'P',
    'tagNameSequenceNumber': '4713',
    'tagNameSuffix': None,
    'equipmentDescription': None,
    'designPressureHead': None,
    'designVolumeFlowRate': None,
    'dexpi_class': 'CentrifugalPump',
    'node_type': 'equipment',
    'x': 150.5,
    'y': 200.3,
    'pos': (150.5, 200.3)
})
```

### Exemplo de Nó (Nozzle)

```python
('603b4f53-367c-48a1-8bbf-ba0dfc6bdee8', {
    'nominalPressureNumericalValueRepresentation': None,
    'subTagName': 'N-1',
    'dexpi_class': 'Nozzle',
    'node_type': 'nozzle',
    'x': 155.0,
    'y': 195.0,
    'pos': (155.0, 195.0)
})
```

### Exemplo de Aresta

```python
('230e36d3-0420-4132-b399-dc550de5e696',  # source: CentrifugalPump P-4713
 '603b4f53-367c-48a1-8bbf-ba0dfc6bdee8',  # target: Nozzle N-1
 {
     'connection_type': 'ownership',
     'dexpi_class': 'has_nozzle'
 })
```

---

## 🔧 Uso Típico

```python
from pydexpi.loaders.pnid_serializer import PnIDProteusSerializer
from pydexpi.loaders.pnid_graph_loader import PnIDGraphLoader

# 1. Carregar modelo DEXPI
serializer = PnIDProteusSerializer()
dexpi_model = serializer.load("data", "C01V04-VER.EX01.xml")

# 2. Converter para grafo
graph_loader = PnIDGraphLoader(plant_model=dexpi_model)
graph = graph_loader.dexpi_to_graph(dexpi_model)

# 3. Acessar estatísticas
print(f"Nós: {len(graph.nodes)}")
print(f"Arestas: {len(graph.edges)}")

# 4. Visualizar
fig = graph_loader.draw_process_plotly()
fig.show()

# 5. Acessar dados
for node_id, node_data in graph.nodes(data=True):
    print(f"{node_data['dexpi_class']}: {node_data.get('tagName', node_id[:8])}")

for source, target, edge_data in graph.edges(data=True):
    print(f"{source[:8]} -[{edge_data['dexpi_class']}]-> {target[:8]}")
```

---

## 📈 Ingestão no Neo4j

### Mapeamento de Labels

Para ingestão no Neo4j, recomenda-se usar:

| Fonte | Label Neo4j | Propriedade ID |
|-------|-------------|----------------|
| `node_type` | Label primário (Equipment, Nozzle, etc.) | `neo4j_id` |
| `dexpi_class` | Label secundário (CentrifugalPump, etc.) | `dexpi_uuid` |
| `dexpi_class` da aresta | Tipo de relacionamento (HAS_NOZZLE, etc.) | - |

### Queries Úteis no Neo4j

```cypher
// Ver todos os equipamentos
MATCH (e:Equipment) 
RETURN e.neo4j_id, e.dexpi_class, e.tagName

// Traçar caminho de fluxo
MATCH path = (start:Equipment)-[:CONNECTS_TO|CONTAINS_COMPONENT*]-(end:Equipment)
WHERE start.neo4j_id = 'P-4713'
RETURN path LIMIT 5

// Ver sistema de controle
MATCH (a:Actuator)-[:CONTROLS]->(v)
RETURN a.neo4j_id, v.neo4j_id, v.dexpi_class

// Equipamento com seus nozzles
MATCH (e:Equipment)-[:HAS_NOZZLE]->(n:Nozzle)
RETURN e.neo4j_id, collect(n.subTagName) as nozzles
```

---

## ⚠️ Limitações e Considerações

1. **Conversão Inversa**: O método `graph_to_dexpi()` ainda não está implementado
2. **Posições**: Nem todos os objetos DEXPI possuem informação de posição
3. **PipeTee**: A conexão de Tees a pipes derivados depende da estrutura do XML
4. **Validação**: A validação é flexível para permitir conexões customizadas de P&ID

---

## 📚 Referências

- [DEXPI Specification](https://www.dexpi.org/)
- [NetworkX Documentation](https://networkx.org/)
- [Neo4j Graph Database](https://neo4j.com/)
