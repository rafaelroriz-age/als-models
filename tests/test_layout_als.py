from src.serving import layout_als


def test_pagina_padrao_als():
    h = layout_als.pagina("Título", '<header class="top"><h1>x</h1></header><section><h2>1 Um</h2>a</section>'
                                    '<section><h2>Dois</h2>b</section>')
    assert 'class="app-header"' in h and 'class="hdr-logo"' in h and "data:image/png;base64," in h
    assert h.count('<a href="#sec-') == 2 and 'id="sec-2"' in h
    assert 'id="print-cover"' in h and "--als-navy:#003DA5" in h
