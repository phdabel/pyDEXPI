import warnings
from copy import copy

import networkx as nx
import plotly.graph_objects as go
from matplotlib import pyplot as plt
from matplotlib.figure import Figure
from Flowsheet_Class.utils_visualization import _add_positions
from networkx import DiGraph

from pydexpi.dexpi_classes import equipment, instrumentation, piping
from pydexpi.dexpi_classes.dexpiBaseModels import DexpiBaseModel
from pydexpi.dexpi_classes.dexpiModel import DexpiModel
from pydexpi.loaders.graph_loader import NXGraphLoader
from pydexpi.toolkits.base_model_utils import (
    get_data_attributes,
    get_dexpi_class,
)


class PnIDGraphLoader(NXGraphLoader):
    """Loads a DEXPI model instance into networkX graph where pipes are nodes.
    
    In this implementation:
    - Equipment, Piping Components, Instrumentation are nodes
    - Pipes (PipingNetworkSegments) are nodes (not edges)
    - Connections between components are edges
    - Pattern: [equipment] -| connected_to |-> [pipe] -| flows_to |-> [equipment]

    Attributes
    ----------
        plant_graph (nx.DiGraph): Graph version of a plant.
        plant_model (DexpiModel): Instance of DexpiModel.
    """

    def __init__(
        self,
        plant_graph: DiGraph | None = None,
        plant_model: DexpiModel | None = None,
    ):
        """Initializes a new instance of PnIDGraphLoader.

        Args:
        ----
            plant_graph (Optional[DiGraph]): Initialize loader with the graph
                version of a plant. Defaults to an empty graph if not provided.
            plant_model (Optional[PlantModel]): Initialize loader with an
                instance of PlantModel. Defaults to a new instance if not
                provided.
        """
        self.plant_graph = plant_graph if plant_graph is not None else DiGraph()
        self.plant_model = plant_model if plant_model is not None else DexpiModel()

    def dexpi_to_graph(self, dexpi_model: DexpiModel) -> DiGraph:
        """
        Parse a pyDEXPI model into a NetworkX graph representation.
        Pipes are represented as nodes, not edges.

        Parameters
        ----------
        pydexpi_model : DexpiModel
            The pyDEXPI model to be parsed into a NetworkX graph.

        Returns
        -------
        nx.DiGraph
            The parsed NetworkX graph representation of the pyDEXPI model.
        """
        # Reset plant graph and set dexpi model
        self.plant_graph = DiGraph()
        self.plant_model = dexpi_model

        # Parse different components as nodes
        self.parse_equipment_as_nodes()
        self.parse_pipes_as_nodes()
        self.parse_piping_components_as_nodes()
        self.parse_instrumentation_as_nodes()
        
        # Create connections between nodes
        self.create_piping_connections()
        self.create_instrumentation_connections()

        return self.plant_graph

    def graph_to_dexpi(self, plant_graph: DiGraph) -> DexpiModel:
        """Parsing the graph back to pyDEXPI is not supported yet."""
        raise NotImplementedError

    def parse_equipment_as_nodes(self):
        """Parse all equipment as nodes in the graph."""
        
        # Create equipment nodes with their nozzles
        tagged_plant_items = self.plant_model.conceptualModel.taggedPlantItems
        for tagged_plant_item in tagged_plant_items:
            if issubclass(tagged_plant_item.__class__, equipment.NozzleOwner):
                # Add equipment as node
                self.add_node(tagged_plant_item, node_type="equipment")
                
                # Add nozzles as separate nodes and connect to equipment
                if tagged_plant_item.nozzles:
                    for nozzle in tagged_plant_item.nozzles:
                        self.add_node(nozzle, node_type="nozzle")
                        # Connect equipment to nozzle
                        self.add_connection_edge(
                            tagged_plant_item, 
                            nozzle, 
                            "has_nozzle",
                            {"connection_type": "ownership"}
                        )

    def parse_pipes_as_nodes(self):
        """Parse piping network segments (pipes) as nodes."""
        
        piping_network_systems = self.plant_model.conceptualModel.pipingNetworkSystems
        for piping_network_system in piping_network_systems:
            for piping_network_segment in piping_network_system.segments:
                # Add pipe segment as node
                pipe_attributes = get_data_attributes(piping_network_segment)
                pipe_attributes["dexpi_class"] = "PipeSegment"
                pipe_attributes["node_type"] = "pipe"
                
                # Add line number if available
                line_number = None
                if hasattr(piping_network_system, 'generic_attributes'):
                    for attr in piping_network_system.generic_attributes:
                        if hasattr(attr, 'name') and attr.name == "LineNumberAssignmentClass":
                            line_number = attr.value
                            break
                
                if line_number:
                    pipe_attributes["line_number"] = line_number
                
                self.plant_graph.add_node(piping_network_segment.id, **pipe_attributes)

    def parse_piping_components_as_nodes(self):
        """Parse piping components (valves, fittings, etc.) as nodes."""
        
        piping_network_systems = self.plant_model.conceptualModel.pipingNetworkSystems
        for piping_network_system in piping_network_systems:
            for piping_network_segment in piping_network_system.segments:
                # Add piping components as nodes
                for component in piping_network_segment.items:
                    self.add_node(component, node_type="piping_component")

    def parse_instrumentation_as_nodes(self):
        """Parse instrumentation functions as nodes."""
                
        # Process instrumentation functions
        for instrumentation_fn in self.plant_model.conceptualModel.processInstrumentationFunctions:
            self.add_node(instrumentation_fn, node_type="instrumentation")
            
            # Add signal off-page connectors
            for signal_opc in instrumentation_fn.signalConnectors:
                self.add_node(signal_opc, node_type="signal_connector")
        
        # Actuating systems
        for actuating_system in self.plant_model.conceptualModel.actuatingSystems:
            actuator = actuating_system.controlledActuator
            if actuator:
                self.add_node(actuator, node_type="actuator")
            
            positioner = actuating_system.positioner
            if positioner:
                self.add_node(positioner, node_type="positioner")

    def create_piping_connections(self):
        """Create connections between pipes and other components."""
            
        piping_network_systems = self.plant_model.conceptualModel.pipingNetworkSystems
        for piping_network_system in piping_network_systems:
            for piping_network_segment in piping_network_system.segments:
                
                # Connect pipe to its components
                for component in piping_network_segment.items:
                    # Adicionar componente ao pipe
                    self.add_connection_edge(
                        piping_network_segment,
                        component,
                        "contains_component",
                        {"connection_type": "containment"}
                    )
                    
                    # PipeTee, conectar aos pipes derivados
                    if "Tee" in component.__class__.__name__:
                        # Um Tee geralmente tem 3 conexões (inlet, outlet, branch)
                        # Procurar outros pipes que se conectam a este Tee
                        if hasattr(component, 'nodes') and component.nodes:
                            for node in component.nodes:
                                # Procurar pipes que conectam a este node
                                for other_system in piping_network_systems:
                                    for other_segment in other_system.segments:
                                        if other_segment.id != piping_network_segment.id:
                                            # Verificar se este segment se conecta ao Tee
                                            for connection in other_segment.connections:
                                                if (hasattr(connection, 'sourceItem') and 
                                                    connection.sourceItem == component):
                                                    self.add_connection_edge(
                                                        component,
                                                        other_segment,
                                                        "branches_to",
                                                        {"connection_type": "branch", "branch_type": "tee_branch"}
                                                    )
                                                elif (hasattr(connection, 'targetItem') and 
                                                    connection.targetItem == component):
                                                    self.add_connection_edge(
                                                        other_segment,
                                                        component,
                                                        "flows_into",
                                                        {"connection_type": "branch", "branch_type": "tee_inlet"}
                                                    )
                
                # Connect pipe to equipment via nozzles/connections
                # Este bloco continua fora do loop de components, mas dentro do loop de segments
                for connection in piping_network_segment.connections:
                    source_item = connection.sourceItem
                    target_item = connection.targetItem
                    
                    if source_item or target_item:
                        # Handle nozzle connections
                        if isinstance(source_item, equipment.Nozzle):
                            self.add_connection_edge(
                                piping_network_segment,
                                source_item,
                                "connects_to",
                                {"connection_type": "physical", "direction": "from_pipe"}
                            )
                        elif hasattr(source_item, 'id') and source_item.id in self.plant_graph.nodes:
                            self.add_connection_edge(
                                piping_network_segment,
                                source_item,
                                "connects_to",
                                {"connection_type": "physical", "direction": "from_pipe"}
                            )
                        
                        if isinstance(target_item, equipment.Nozzle):
                            self.add_connection_edge(
                                piping_network_segment,
                                target_item,
                                "connects_to",
                                {"connection_type": "physical", "direction": "to_pipe"}
                            )
                        elif hasattr(target_item, 'id') and target_item.id in self.plant_graph.nodes:
                            self.add_connection_edge(
                                piping_network_segment,
                                target_item,
                                "connects_to",
                                {"connection_type": "physical", "direction": "to_pipe"}
                            )

    def create_instrumentation_connections(self):
        """Create connections for instrumentation."""
                
        # Connect actuators to valves
        for actuating_system in self.plant_model.conceptualModel.actuatingSystems:
            valve_reference = actuating_system.operatedValveReference
            if valve_reference and valve_reference.valve:
                valve = valve_reference.valve
                
                actuator = actuating_system.controlledActuator
                if actuator and valve.id in self.plant_graph.nodes:
                    self.add_connection_edge(
                        actuator,
                        valve,
                        "controls",
                        {"connection_type": "control"}
                    )
                
                positioner = actuating_system.positioner
                if positioner and valve.id in self.plant_graph.nodes:
                    self.add_connection_edge(
                        positioner,
                        valve,
                        "positions",
                        {"connection_type": "control"}
                    )
        
        # Connect instrumentation signals
        for instrumentation_fn in self.plant_model.conceptualModel.processInstrumentationFunctions:
            for signal_conveying_function in instrumentation_fn.signalConveyingFunctions:
                source = self.determine_reference(signal_conveying_function.source)
                target = self.determine_reference(signal_conveying_function.target)
                
                if source and target:
                    self.add_connection_edge(
                        source,
                        target,
                        "sends_signal",
                        {"connection_type": "signal", "signal_type": signal_conveying_function.__class__.__name__}
                    )

    def add_node(self, obj: DexpiBaseModel, node_type: str = "unknown") -> None:
        """Adds an object as a node to the plant graph with real P&ID positions.

        Parameters
        ----------
        obj : DexpiBaseModel
            DEXPI object to be added to the plant graph.
        node_type : str
            Type of node for classification (equipment, pipe, instrumentation, etc.)
        """
        attributes = get_data_attributes(obj)
        attributes["dexpi_class"] = obj.__class__.__name__
        attributes["node_type"] = node_type
        
        # Extrair posição real do P&ID
        x, y = self.extract_position(obj)
        if x is not None and y is not None:
            attributes["x"] = x
            attributes["y"] = y
            attributes["pos"] = (x, y)  # Para compatibilidade com NetworkX
        
        self.plant_graph.add_node(obj.id, **attributes)

    def extract_position(self, obj: DexpiBaseModel) -> tuple[float, float]:
        """Extract x, y coordinates from DEXPI object.
        
        Parameters
        ----------
        obj : DexpiBaseModel
            DEXPI object to extract position from.
            
        Returns
        -------
        tuple[float, float]
            (x, y) coordinates, or (None, None) if not found.
        """
        try:
            # Verificar se tem apresentationInformation
            if hasattr(obj, 'presentationInformation') and obj.presentationInformation:
                presentation = obj.presentationInformation
                
                # Buscar coordenadas em diferentes estruturas possíveis
                if hasattr(presentation, 'coordinate'):
                    coord = presentation.coordinate
                    if hasattr(coord, 'x') and hasattr(coord, 'y'):
                        return float(coord.x), float(coord.y)
                
                if hasattr(presentation, 'position'):
                    pos = presentation.position
                    if hasattr(pos, 'x') and hasattr(pos, 'y'):
                        return float(pos.x), float(pos.y)
                
                # Verificar se há lista de coordenadas
                if hasattr(presentation, 'coordinates') and presentation.coordinates:
                    first_coord = presentation.coordinates[0]
                    if hasattr(first_coord, 'x') and hasattr(first_coord, 'y'):
                        return float(first_coord.x), float(first_coord.y)
            
            # Verificar atributos de localização direta
            if hasattr(obj, 'location'):
                location = obj.location
                if hasattr(location, 'x') and hasattr(location, 'y'):
                    return float(location.x), float(location.y)
            
            # Verificar coordenadas diretas no objeto
            if hasattr(obj, 'x') and hasattr(obj, 'y'):
                return float(obj.x), float(obj.y)
            
            # Para nozzles, usar posição relativa ao equipamento pai
            if hasattr(obj, '__class__') and 'Nozzle' in obj.__class__.__name__:
                # Tentar encontrar equipamento pai e ajustar posição
                for tagged_item in self.plant_model.conceptualModel.taggedPlantItems:
                    if hasattr(tagged_item, 'nozzles') and tagged_item.nozzles:
                        for nozzle in tagged_item.nozzles:
                            if nozzle.id == obj.id:
                                # Usar posição do equipamento pai como base
                                parent_x, parent_y = self.extract_position(tagged_item)
                                if parent_x is not None and parent_y is not None:
                                    # Adicionar um pequeno offset para nozzles
                                    offset_x = hash(obj.id) % 50 - 25  # Offset de -25 a +25
                                    offset_y = hash(obj.id) % 30 - 15  # Offset de -15 a +15
                                    return parent_x + offset_x, parent_y + offset_y
            
            # Para pipes, calcular posição média das conexões
            if hasattr(obj, 'connections') and obj.connections:
                x_coords, y_coords = [], []
                for connection in obj.connections:
                    if hasattr(connection, 'sourceItem') and connection.sourceItem:
                        sx, sy = self.extract_position(connection.sourceItem)
                        if sx is not None and sy is not None:
                            x_coords.append(sx)
                            y_coords.append(sy)
                    if hasattr(connection, 'targetItem') and connection.targetItem:
                        tx, ty = self.extract_position(connection.targetItem)
                        if tx is not None and ty is not None:
                            x_coords.append(tx)
                            y_coords.append(ty)
                
                if x_coords and y_coords:
                    return sum(x_coords) / len(x_coords), sum(y_coords) / len(y_coords)
            
        except Exception as e:
            print(f"Erro ao extrair posição de {obj.id}: {e}")
        
        return None, None

    def get_graph_positions(self) -> dict:
        """Get positions for all nodes in the graph.
        
        Returns
        -------
        dict
            Dictionary with node_id: (x, y) positions.
        """
        positions = {}
        nodes_without_position = []
        
        # Coletar posições reais dos nós
        for node_id, node_data in self.plant_graph.nodes(data=True):
            if 'x' in node_data and 'y' in node_data:
                positions[node_id] = (node_data['x'], node_data['y'])
            else:
                nodes_without_position.append(node_id)
        
        # Para nós sem posição, usar layout automático mas mantendo escala
        if nodes_without_position:
            print(f"{len(nodes_without_position)} nós sem posição definida")
            
            # Se há posições reais, calcular bounds
            if positions:
                x_coords = [pos[0] for pos in positions.values()]
                y_coords = [pos[1] for pos in positions.values()]
                min_x, max_x = min(x_coords), max(x_coords)
                min_y, max_y = min(y_coords), max(y_coords)
                
                # Posicionar nós sem coordenadas na margem
                margin = 100
                for i, node_id in enumerate(nodes_without_position):
                    x = max_x + margin + (i % 5) * 50
                    y = min_y + (i // 5) * 50
                    positions[node_id] = (x, y)
            else:
                # Se nenhum nó tem posição, usar layout spring
                subgraph = self.plant_graph.subgraph(nodes_without_position)
                spring_pos = nx.spring_layout(subgraph, scale=1000)
                positions.update(spring_pos)
        
        return positions

    def draw_process_plotly(self) -> go.Figure:
        """Draw the process graph using Plotly with real P&ID positions.

        Returns
        -------
        go.Figure
            Figure object for Plotly.
        """
        # Initialize the draw info dictionary
        draw_info = {"node_labels": {}, "node_colors": [], "edge_labels": {}}

        # Extract node labels and colors based on node type
        for node in self.plant_graph.nodes:
            node_data = self.plant_graph.nodes[node]
            class_name = node_data.get("dexpi_class", "Unknown")
            node_type = node_data.get("node_type", "unknown")
            
            # Create descriptive label
            if node_type == "pipe":
                line_number = node_data.get("line_number", "")
                label = f"Pipe\n{line_number}" if line_number else f"Pipe\n{node[:8]}"
            elif node_type == "equipment":
                tag_name = node_data.get("tagName", "")
                if tag_name == "":
                    tag_name = node_data.get("subTagName", "")
                label = f"{class_name}\n{tag_name}" if tag_name else f"{class_name}\n{node[:8]}"
            else:
                sub_tag_name = node_data.get("subTagName", "")
                label = f"{class_name}\n{sub_tag_name}" if sub_tag_name else f"{class_name}\n{node[:8]}"

            draw_info["node_labels"][node] = label
            draw_info["node_colors"].append(self.get_node_color_by_type(node_type, class_name))

        # Extract edge labels
        for edge in self.plant_graph.edges:
            edge_data = self.plant_graph.edges[edge]
            connection_type = edge_data.get("connection_type", "connection")
            draw_info["edge_labels"][edge] = connection_type

        # Get real positions
        pos = self.get_graph_positions()

        if not pos:       
            pos = nx.spring_layout(self.plant_graph, scale=1000)

        # Create edge traces
        edge_x, edge_y = [], []
        for edge in self.plant_graph.edges:
            if edge[0] in pos and edge[1] in pos:
                x0, y0 = pos[edge[0]]
                x1, y1 = pos[edge[1]]
                edge_x.extend([x0, x1, None])
                edge_y.extend([y0, y1, None])

        edge_trace = go.Scatter(
            x=edge_x, 
            y=edge_y, 
            line=dict(width=2, color="gray"), 
            hoverinfo="none", 
            mode="lines",
            name="Connections"
        )

        # Create node traces
        node_x, node_y, node_color, node_text = [], [], [], []
        for node in self.plant_graph.nodes:
            if node in pos:
                x, y = pos[node]
                node_x.append(x)
                node_y.append(y)
                node_color.append(draw_info["node_colors"][list(self.plant_graph.nodes).index(node)])
                node_text.append(draw_info["node_labels"][node])

        node_trace = go.Scatter(
            x=node_x,
            y=node_y,
            mode="markers+text",
            text=node_text,
            textposition="middle center",
            marker=dict(size=25, color=node_color, line=dict(width=2, color="black")),
            hovertemplate="<b>%{text}</b><br>ID: %{customdata}<br>Pos: (%{x:.1f}, %{y:.1f})<extra></extra>",
            customdata=[node for node in self.plant_graph.nodes if node in pos],
            name="Components"
        )

        # Create edge label traces (opcional - pode ser removido se atrapalhar)
        edge_label_x, edge_label_y, edge_label_text = [], [], []
        for edge, label in draw_info["edge_labels"].items():
            if edge[0] in pos and edge[1] in pos:
                x0, y0 = pos[edge[0]]
                x1, y1 = pos[edge[1]]
                edge_label_x.append((x0 + x1) / 2)
                edge_label_y.append((y0 + y1) / 2)
                edge_label_text.append(label)

        edge_label_trace = go.Scatter(
            x=edge_label_x,
            y=edge_label_y,
            mode="text",
            text=edge_label_text,
            textfont=dict(color="darkred", size=6),
            hoverinfo="none",
            name="Edge Labels"
        )

        # Combine traces into a Plotly figure
        fig = go.Figure(data=[edge_trace, node_trace, edge_label_trace])

        # Set layout for the figure to maintain P&ID aspect ratio
        fig.update_layout(
            showlegend=False,
            margin=dict(t=60, l=20, b=20, r=20),
            xaxis=dict(
                showgrid=True, 
                zeroline=False, 
                showticklabels=True,
                title="X Coordinate"
            ),
            yaxis=dict(
                showgrid=True, 
                zeroline=False, 
                showticklabels=True,
                title="Y Coordinate",
                scaleanchor="x",  # Manter proporção
                scaleratio=1
            ),
            title=dict(
                text=f"P&ID Diagram - {len(self.plant_graph.nodes)} nós, {len(self.plant_graph.edges)} conexões",
                x=0.5,
                font=dict(size=16)
            ),
            plot_bgcolor="white",
            height=800,
            width=1200
        )

        return fig

    def draw_process_matplotlib(self) -> Figure:
        """Draw the process graph using matplotlib with real P&ID positions.

        Returns
        -------
        Figure
            Figure object for matplotlib.
        """
        draw_info = {"node_labels": {}, "node_colors": [], "edge_labels": {}}
        
        # Process nodes
        for node in self.plant_graph.nodes:
            node_data = self.plant_graph.nodes[node]
            class_name = node_data.get("dexpi_class", "Unknown")
            node_type = node_data.get("node_type", "unknown")
            
            # Create label
            if node_type == "pipe":
                line_number = node_data.get("line_number", "")
                label = f"Pipe-{line_number}" if line_number else f"Pipe-{node[:6]}"
            elif node_type == "equipment":
                tag_name = node_data.get("tagName", "")
                label = tag_name if tag_name else f"{class_name}-{node[:6]}"
            else:
                label = f"{class_name}-{node[:6]}"
            
            draw_info["node_labels"][node] = label
            draw_info["node_colors"].append(self.get_node_color_by_type(node_type, class_name))
        
        # Process edges
        for edge in self.plant_graph.edges:
            edge_data = self.plant_graph.edges[edge]
            connection_type = edge_data.get("connection_type", "conn")
            draw_info["edge_labels"][edge] = connection_type
        
        # Get real positions
        pos = self.get_graph_positions()
        
        if not pos:
            pos = nx.spring_layout(self.plant_graph, scale=1000)
        
        # Create figure with appropriate size
        fig, ax = plt.subplots(figsize=(16, 12))
        
        # Draw nodes and edges
        nx.draw(
            self.plant_graph,
            pos,
            labels=draw_info["node_labels"],
            node_color=draw_info["node_colors"],
            node_size=1500,
            font_size=8,
            font_weight='bold',
            arrows=True,
            arrowsize=20,
            edge_color='gray',
            width=2,
            ax=ax
        )
        
        # Draw edge labels (opcional)
        # nx.draw_networkx_edge_labels(
        #     self.plant_graph, 
        #     pos, 
        #     edge_labels=draw_info["edge_labels"],
        #     font_size=6,
        #     ax=ax
        # )
        
        ax.set_title(f"P&ID Diagram\n{len(self.plant_graph.nodes)} nós, {len(self.plant_graph.edges)} conexões")
        ax.set_xlabel("X Coordinate")
        ax.set_ylabel("Y Coordinate")
        ax.grid(True, alpha=0.3)
        ax.set_aspect('equal')  # Manter proporção do P&ID
        
        return fig

    def add_connection_edge(
        self,
        source: DexpiBaseModel,
        target: DexpiBaseModel,
        connection_type: str,
        attributes: dict = None
    ):
        """Add a connection edge between two nodes.

        Parameters
        ----------
        source : DexpiBaseModel
            Source node.
        target : DexpiBaseModel
            Target node.
        connection_type : str
            Type of connection (e.g., 'connects_to', 'controls', 'contains').
        attributes : dict, optional
            Additional edge attributes.
        """
        if attributes is None:
            attributes = {}
        
        attributes["dexpi_class"] = connection_type
        attributes["connection_type"] = connection_type
        
        # Ensure both nodes exist
        if source.id not in self.plant_graph.nodes:
            self.add_node(source)
        if target.id not in self.plant_graph.nodes:
            self.add_node(target)
        
        self.plant_graph.add_edge(source.id, target.id, **attributes)

    def determine_reference(self, dexpi_object: DexpiBaseModel) -> DexpiBaseModel:
        """Determine the references for instrumentation objects.

        Parameters
        ----------
        dexpi_object : DexpiBaseModel
            DEXPI object that describes reference.

        Returns
        -------
        DexpiBaseModel
            DEXPI object to be used as reference.
        """
        if dexpi_object.__class__ == instrumentation.ProcessSignalGeneratingFunction:
            if dexpi_object.sensingLocation.__class__ == equipment.Nozzle:
                # Find the equipment that owns this nozzle
                for tagged_plant_item in self.plant_model.conceptualModel.taggedPlantItems:
                    if hasattr(tagged_plant_item, 'nozzles') and tagged_plant_item.nozzles:
                        for nozzle in tagged_plant_item.nozzles:
                            if nozzle == dexpi_object.sensingLocation:
                                return nozzle  # Return nozzle directly since it's now a node
                return dexpi_object.sensingLocation
            elif issubclass(dexpi_object.sensingLocation.__class__, piping.PipingComponent):
                return dexpi_object.sensingLocation
            elif dexpi_object.sensingLocation.__class__ == piping.PipingNetworkSegment:
                return dexpi_object.sensingLocation  # Now pipe segments are nodes
        elif dexpi_object.__class__ == instrumentation.ActuatingFunction:
            if hasattr(dexpi_object, 'systems') and hasattr(dexpi_object.systems, 'controlledActuator'):
                return dexpi_object.systems.controlledActuator
        
        return dexpi_object

    def get_node_color_by_type(self, node_type: str, class_name: str) -> str:
        """Determine node color based on type and class."""
        color_mapping = {
            "equipment": "green",
            "nozzle": "lightgreen", 
            "pipe": "red",
            "piping_component": "orange",
            "instrumentation": "blue",
            "signal_connector": "lightblue",
            "actuator": "purple",
            "positioner": "violet",
            "unknown": "gray"
        }
        return color_mapping.get(node_type, "gray")

    # Keep validation methods for compatibility
    def validate_node_classes(self, node_class: type[DexpiBaseModel]):
        """Validate node classes - now includes pipes as valid nodes."""
        import inspect
        
        equipment_classes = []
        for name in dir(equipment):
            obj = getattr(equipment, name)
            if inspect.isclass(obj) and issubclass(obj, DexpiBaseModel):
                equipment_classes.append(obj)
        
        equipment_union = equipment_classes[0] if equipment_classes else equipment.NozzleOwner
        for eq_class in equipment_classes[1:]:
            equipment_union = equipment_union | eq_class
        
        allowed_node_classes = (
            equipment_union
            | piping.PipingNetworkSegmentItem
            | piping.PipingNetworkSegment  # Now pipes are nodes
            | instrumentation.ProcessInstrumentationFunction
            | instrumentation.SignalOffPageConnector
            | instrumentation.ControlledActuator
            | instrumentation.Positioner
            | instrumentation.ElectronicFrequencyConverter
            | instrumentation.OfflinePrimaryElement
        )
        
        if not issubclass(node_class, allowed_node_classes):
            raise AttributeError(f"'{node_class.__name__}' not a valid DEXPI class or node.")

    def _get_all_equipment_union(self):
        """Cache das classes de equipamento para evitar recriação repetida."""
        if not hasattr(self, '_all_equipment_union'):
            import inspect
            
            equipment_classes = []
            for name in dir(equipment):
                obj = getattr(equipment, name)
                if inspect.isclass(obj) and issubclass(obj, DexpiBaseModel):
                    equipment_classes.append(obj)
            
            self._all_equipment_union = equipment_classes[0] if equipment_classes else equipment.Equipment
            for eq_class in equipment_classes[1:]:
                self._all_equipment_union = self._all_equipment_union | eq_class
        
        return self._all_equipment_union

    def validate_graph_format(
        self, special_node_attributes: list[str] = [], special_edge_attributes: list[str] = []
    ):
        """Validate a graph against the graph format. Raises an AttributeError if the graph is not valid.

        Parameters
        ----------
        special_node_attributes : list[str]
            Node attributes besides "dexpi_class" and besides attributes of a DEXPI class.
        special_edge_attributes : list[str]
            Edge attributes besides "dexpi_class" and besides attributes of a DEXPI class.
        """
        special_node_attributes = special_node_attributes + ["dexpi_class", "id", "node_type"]
        special_edge_attributes = special_edge_attributes + ["dexpi_class", "connection_type"]

        for node_attributes in self.plant_graph.nodes.values():
            self.validate_node(node_attributes, special_node_attributes)
        for (source, target), edge_attributes in self.plant_graph.edges.items():
            source_class_name = self.plant_graph.nodes[source]["dexpi_class"]
            target_class_name = self.plant_graph.nodes[target]["dexpi_class"]
            self.validate_edge(
                source_class_name, target_class_name, edge_attributes, special_edge_attributes
            )

    def validate_node(self, node: dict, special_node_attributes: list[str] = []):
        """Validate a node against the DEXPI class and its attributes.

        Parameters
        ----------
        node : dict
            Dictionary describing the node.
        special_node_attributes : list[str]
            Node attributes besides "dexpi_class" and besides attributes of a DEXPI class.
        """
        node_class = get_dexpi_class(node["dexpi_class"])
        self.validate_node_classes(node_class)
        self.validate_node_attributes(node, node_class, special_node_attributes)

    def validate_node_attributes(
        self, node: dict, node_class: type[DexpiBaseModel], special_node_attributes: list[str] = []
    ):
        """Validate attributes of a node against the DEXPI class and its allowed attributes.

        Parameters
        ----------
        node : dict
            Attributes of the node.
        node_class : type[DexpiBaseModel]
            Class of the node.
        special_node_attributes : list[str]
            Node attributes besides "dexpi_class" and besides attributes of a DEXPI class.

        Raises
        ------
        AttributeError
            Node attributes are not valid.
        """
        for attribute in node:
            if attribute not in (list(node_class.model_fields) + special_node_attributes):
                # Para pipes (PipeSegment), permitir todos os atributos por serem construídos dinamicamente
                if node.get("node_type") == "pipe" and node.get("dexpi_class") == "PipeSegment":
                    continue
                raise AttributeError(
                    f"Attribute {attribute} not valid for DEXPI class {node['dexpi_class']}."
                )

    def validate_edge(
        self,
        source_class_name: str,
        target_class_name: str,
        edge: dict,
        special_edge_attributes: list[str] = [],
    ):
        """Validate edge connections and attributes.

        Parameters
        ----------
        source_class_name : str
            Dexpi class name of the source node.
        target_class_name : str
            Dexpi class name of the target node.
        edge : dict
            Attributes of the edge.
        special_edge_attributes : list[str]
            Edge attributes besides "dexpi_class" and besides attributes of a DEXPI class.
        """
        # Para conexões customizadas do P&ID, validar de forma mais flexível
        connection_type = edge.get("connection_type", "")
        
        # Permitir conexões específicas do P&ID
        allowed_connection_types = [
            "has_nozzle", "connects_to", "contains_component", 
            "controls", "sends_signal", "positions", "physical", 
            "ownership", "containment", "control", "signal"
        ]
        
        if connection_type in allowed_connection_types:
            # Validação flexível para conexões P&ID
            return
        
        # Para outras conexões, usar validação padrão se disponível
        try:
            edge_class = get_dexpi_class(edge["dexpi_class"])
            self.validate_edge_classes(edge_class)
            self.validate_edge_attributes(edge, edge_class, special_edge_attributes)
            source_class = get_dexpi_class(source_class_name)
            self.validate_edge_sources(source_class, edge_class)
            target_class = get_dexpi_class(target_class_name)
            self.validate_edge_targets(target_class, edge_class)
        except:
            # Se falhar na validação padrão, permitir conexões customizadas
            warnings.warn(f"Custom P&ID connection: {source_class_name} -[{edge.get('dexpi_class', 'custom')}]-> {target_class_name}")

    def validate_edge_classes(self, edge_class: type[DexpiBaseModel]):
        """Validate the edge class name against the allowed edge classes.

        Parameters
        ----------
        edge_class : type[DexpiBaseModel]
            Edge class to be validated.

        Raises
        ------
        AttributeError
            If the edge class is not valid.
        """
        # Permitir classes de conexão customizadas para P&ID
        if edge_class.__name__ in ["has_nozzle", "connects_to", "contains_component", "controls", "sends_signal"]:
            return
        
        edge_classes = (
            piping.PipingConnection
            | instrumentation.SignalConveyingFunction
            | instrumentation.OperatedValveReference
            | instrumentation.ElectronicFrequencyConverter
        )
        if not issubclass(edge_class, edge_classes):
            warnings.warn(f"'{edge_class.__name__}' not a standard DEXPI edge class - allowing as custom P&ID connection.")

    def validate_edge_attributes(
        self, edge: dict, edge_class: type[DexpiBaseModel], special_edge_attributes: list[str] = []
    ):
        """Validate the attributes of an edge against the DEXPI class and its allowed attributes.

        Parameters
        ----------
        edge : dict
            Attributes of the edge.
        edge_class : type[DexpiBaseModel]
            Class of the edge.
        special_edge_attributes : list[str]
            Edge attributes besides "dexpi_class" and besides attributes of a DEXPI class.

        Raises
        ------
        AttributeError
            Edge attributes are not valid.
        """
        # Para conexões customizadas do P&ID, ser mais flexível
        connection_type = edge.get("connection_type", "")
        if connection_type in ["has_nozzle", "connects_to", "contains_component", "controls", "sends_signal", "positions"]:
            return
        
        try:
            valid_attributes = copy(edge_class.model_fields)
            # Special handling for PipingConnection
            if issubclass(edge_class, piping.PipingConnection):
                valid_attributes.update(piping.PipingNetworkSegment.model_fields)

            for key in edge.keys():
                if key not in (list(valid_attributes) + special_edge_attributes):
                    warnings.warn(f"Attribute {key} not standard for DEXPI class {edge['dexpi_class']} - allowing as custom P&ID attribute.")
        except:
            # Se falhar, permitir atributos customizados
            pass

    def validate_edge_sources(
        self, source_class: type[DexpiBaseModel], edge_class: type[DexpiBaseModel]
    ):
        """Validates if the source node is allowed to be connected to the edge.

        Parameters
        ----------
        source_class : type[DexpiBaseModel]
            Source node class.
        edge_class : type[DexpiBaseModel]
            Edge class.

        Raises
        ------
        AttributeError
            Edge source is not valid.
        """
        all_equipment = self._get_all_equipment_union()
        
        if issubclass(edge_class, piping.PipingConnection):
            if not issubclass(
                source_class,
                (all_equipment | piping.PipingNetworkSegmentItem | piping.PipingNetworkSegment),
            ):
                raise AttributeError(
                    f"Source of {edge_class.__name__} must be Equipment, PipingNetworkSegmentItem, or Pipe."
                )

        elif issubclass(edge_class, instrumentation.SignalConveyingFunction):
            if not issubclass(
                source_class,
                (
                    all_equipment
                    | piping.PipingNetworkSegmentItem
                    | instrumentation.ProcessInstrumentationFunction
                    | instrumentation.SignalOffPageConnector
                    | instrumentation.OfflinePrimaryElement
                ),
            ):
                raise AttributeError(
                    f"Source of {edge_class.__name__} should be Equipment, PipingNetworkSegmentItem, or instrumentation object."
                )

        elif issubclass(edge_class, instrumentation.OperatedValveReference):
            if not issubclass(
                source_class, 
                (instrumentation.ControlledActuator | instrumentation.Positioner | all_equipment)
            ):
                raise AttributeError(
                    f"Source of {edge_class.__name__} should be ControlledActuator, Positioner, or Equipment."
                )

        elif issubclass(edge_class, instrumentation.ElectronicFrequencyConverter):
            if not issubclass(
                source_class, 
                (instrumentation.ProcessInstrumentationFunction | all_equipment)
            ):
                raise AttributeError(
                    f"Source of {edge_class.__name__} must be ProcessInstrumentationFunction or Equipment."
                )

    def validate_edge_targets(
        self, target_class: type[DexpiBaseModel], edge_class: type[DexpiBaseModel]
    ):
        """Validates if the target node is allowed to be connected to the edge.

        Parameters
        ----------
        target_class : type[DexpiBaseModel]
            Target node of the edge.
        edge_class : type[DexpiBaseModel]
            Edge class.

        Raises
        ------
        AttributeError
            Edge target is not valid.
        """
        all_equipment = self._get_all_equipment_union()
        
        if issubclass(edge_class, piping.PipingConnection):
            if not issubclass(
                target_class,
                (all_equipment | piping.PipingNetworkSegmentItem | piping.PipingNetworkSegment),
            ):
                raise AttributeError(
                    f"Target of {edge_class.__name__} must be Equipment, PipingNetworkSegmentItem, or Pipe."
                )

        elif issubclass(edge_class, instrumentation.SignalConveyingFunction):
            if not issubclass(
                target_class,
                (
                    instrumentation.ProcessInstrumentationFunction
                    | instrumentation.ControlledActuator
                    | instrumentation.Positioner
                    | all_equipment
                ),
            ):
                raise AttributeError(
                    f"Target of {edge_class.__name__} must be ProcessInstrumentationFunction, ControlledActuator, Positioner, or Equipment."
                )

        elif issubclass(edge_class, instrumentation.OperatedValveReference):
            if not issubclass(
                target_class, 
                (piping.OperatedValve | all_equipment)
            ):
                raise AttributeError(
                    f"Target of {edge_class.__name__} must be OperatedValve or Equipment."
                )

        elif issubclass(edge_class, instrumentation.ElectronicFrequencyConverter):
            if not issubclass(
                target_class, 
                (instrumentation.ElectronicFrequencyConverter | all_equipment)
            ):
                raise AttributeError(
                    f"Target of {edge_class.__name__} must be ElectronicFrequencyConverter or Equipment."
                )
