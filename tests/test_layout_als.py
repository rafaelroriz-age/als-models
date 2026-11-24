from src.serving import layout_als


def test_pagina_padrao_als():
    h = layout_als.pagina("Título", '<header class="top"><h1>x</h1></header><section><h2>1 Um</h2>a</section>'
                                    '<section><h2>Dois</h2>b</section>')
    assert 'class="app-header"' in h and 'class="hdr-logo"' in h and "data:image/png;base64," in h
    assert h.count('<a href="#sec-') == 2 and 'id="sec-2"' in h
    assert 'id="print-cover"' in h and "--als-navy:#003DA5" in h


def test_logo_sem_arquivo_vira_texto_e_painel_da_referencia(monkeypatch, tmp_path):
    monkeypatch.setattr(layout_als, "LOGO_LOCAL", tmp_path / "nao_existe.png")
    h = layout_als.pagina("T", "<section><h2>A</h2></section>", head="<!--h-->", capa_meta="<div id='cm'></div>")
    assert "data:image/png" not in h and 'class="hdr-badge">ALS<' in h        # repo público: sem PNG versionado
    assert "<!--h--></head>" in h and "<div id='cm'></div>" in h
    for cls in (".filter-bar", ".cbx-panel", ".fchip", ".chart-block", ".seg button.active", ".kpi-label"):
        assert cls in h, cls


def test_relatorio_tecnico_no_layout_als_com_plotly():
    from src.serving import relatorio, viz_als
    from src.serving.dashboard import gerar_sintetico
    fc, al = gerar_sintetico()
    h = relatorio.html({"forecast_consumo": fc, "alertas": al})
    assert 'class="app-header"' in h and "kpi-row" in h and "Como ler" in h
    assert viz_als.PLOTLY_URL in h and 'data-plot="g-total"' in h and "window.ALS.iniciar()" in h
