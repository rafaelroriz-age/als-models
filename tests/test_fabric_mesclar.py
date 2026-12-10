"""fabric_mesclar: células do pacote com os metadados do notebook do Fabric."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fabric_mesclar import mesclar  # noqa: E402


def test_mesclar_mantem_metadados_do_fabric_e_celulas_do_pacote():
    pacote = {"metadata": {"kernelspec": {"name": "x"}}, "cells": [
        {"cell_type": "markdown", "source": "# t", "metadata": {}},
        {"cell_type": "code", "source": ["a = 1\n"], "metadata": {"tags": ["parameters"]}},
        {"cell_type": "code", "source": "print(a)", "metadata": {}, "outputs": [{"x": 1}], "execution_count": 3}]}
    ref = {"metadata": {"dependencies": {"lakehouse": {"default_lakehouse_name": "LakehouseOeL"}}}, "cells": []}
    nb = mesclar(pacote, ref)
    assert nb["metadata"] == ref["metadata"]
    assert [c["source"] for c in nb["cells"]] == ["# t", ["a = 1\n"], "print(a)"]
    assert nb["cells"][1]["metadata"]["tags"] == ["parameters"]
    assert nb["cells"][2]["outputs"] == [] and nb["cells"][2]["execution_count"] is None
    assert nb["cells"][2]["metadata"]["microsoft"]["language_group"] == "synapse_pyspark"


def test_mesclar_sem_referencia_usa_metadados_do_pacote():
    pacote = {"metadata": {"kernelspec": {"name": "x"}}, "cells": []}
    assert mesclar(pacote, None)["metadata"] == pacote["metadata"]


def test_aderencia_tem_construtor_para_o_mesclar():
    import fabric_colar
    from fabric_mesclar import PADRAO
    pacotes, extras = fabric_colar.construtores()
    assert "als_60_aderencia_hierarquica" in extras and "als_kpi_frequencia_real" in extras
    assert set(PADRAO) == pacotes.keys()
