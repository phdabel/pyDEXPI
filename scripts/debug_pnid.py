from pathlib import Path

from pydexpi.loaders.proteus_serializer import ProteusSerializer
from pydexpi.loaders.pnid_graph_loader import PnIDGraphLoader

def main():
    data_dir = Path("/home/abel/workspace/petrobot/notebooks/data")
    xml_path = data_dir / "C01 DEXPI Reference P&ID" / "C01V04-VER.EX01.xml"

    # 1) Serializer (coloque breakpoint dentro do load / parse_piping_network_systems)
    serializer = ProteusSerializer()
    model = serializer.load(xml_path.parent, xml_path.name)

    # 2) Graph loader (coloque breakpoint em dexpi_to_graph / parse_* / create_*_connections)
    loader = PnIDGraphLoader(plant_model=model)
    g = loader.dexpi_to_graph(model)

    print("nodes:", g.number_of_nodes())
    print("edges:", g.number_of_edges())

if __name__ == "__main__":
    main()