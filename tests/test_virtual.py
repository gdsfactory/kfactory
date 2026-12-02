from collections.abc import Callable
from functools import partial
from pathlib import Path

import kfactory as kf
from tests.conftest import Layers


def test_virtual_cell(kcl: kf.KCLayout) -> None:
    c = kcl.vkcell("TEST_VIRTUAL_CELL")
    c.shapes(kcl.find_layer(1, 0)).insert(
        kf.kdb.DPolygon([kf.kdb.DPoint(0, 0), kf.kdb.DPoint(1, 0), kf.kdb.DPoint(0, 1)])
    )


def test_virtual_inst(straight: kf.KCell, kcl: kf.KCLayout) -> None:
    c = kcl.vkcell()
    c << straight


def test_virtual_cell_insert(
    layers: Layers, straight: kf.KCell, wg_enc: kf.LayerEnclosure, kcl: kf.KCLayout
) -> None:
    c = kcl.kcell()

    vc = kcl.vkcell(name="test_virtual_insert")

    e_bend = kf.factories.virtual.euler.virtual_bend_euler_factory(kcl=kcl)(
        width=0.5,
        radius=10,
        layer=layers.WG,
        angle=25,
        enclosure=wg_enc,
    )
    e1 = vc << e_bend
    e2 = vc << e_bend
    e3 = vc << e_bend
    e4 = vc << e_bend
    _s = kf.cells.virtual.straight.virtual_straight(
        width=0.5, length=10, layer=layers.WG, enclosure=wg_enc
    )
    s = vc << _s

    s.connect("o1", e1, "o2")

    e2.connect("o1", s, "o2")
    e3.connect("o1", e2, "o2")
    e4.connect("o2", e3, "o2")
    s2 = vc << straight
    s2.connect("o1", e4, "o1")

    vi = kf.VInstance(vc)
    vi.insert_into(c)


def test_all_angle_route(
    layers: Layers, wg_enc: kf.LayerEnclosure, kcl: kf.KCLayout
) -> None:
    bb = [kf.kdb.DPoint(x, y) for x, y in [(0, 0), (500, 0), (250, 200), (500, 250)]]
    vc = kcl.vkcell(name="test_all_angle")
    kf.routing.aa.optical.route(
        vc,
        width=5,
        backbone=bb,
        straight_factory=partial(
            kf.factories.virtual.straight.virtual_straight_factory(kcl=kcl),
            layer=layers.WG,
            enclosure=wg_enc,
        ),
        bend_factory=partial(
            kf.factories.virtual.euler.virtual_bend_euler_factory(kcl=kcl),
            width=5,
            radius=20,
            layer=layers.WG,
            enclosure=wg_enc,
        ),
    )
    file = Path("test_all_angle.oas")
    vc.write(file)
    assert file.is_file()
    file.unlink()


def test_virtual_connect(
    layers: Layers,
    wg_enc: kf.LayerEnclosure,
    straight_factory_dbu: Callable[..., kf.KCell],
    kcl: kf.KCLayout,
) -> None:
    e_bend = kf.factories.virtual.euler.virtual_bend_euler_factory(kcl=kcl)(
        width=0.5,
        radius=10,
        layer=layers.WG,
        angle=25,
        enclosure=wg_enc,
    )

    wg = straight_factory_dbu(
        width=500, enclosure=wg_enc, layer=layers.WG, length=10_000
    )

    c = kcl.kcell()

    wg1 = c << wg
    wg2 = c << wg

    b1 = c.create_vinst(e_bend)

    b1.connect("o1", wg1, "o2")
    wg2.connect("o1", b1, "o2")


def test_vinst_copy() -> None:
    kcl = kf.KCLayout("VINST_DUP")
    c = kcl.kcell()
    vk = kcl.vkcell()
    vk.name = "vinst_test"
    c.create_vinst(vk)

    c2 = c.dup()

    c.insert_vinsts()

    assert len(c2.vinsts) == 1
    assert c2.vinsts[0].cell is vk


def _square_cells(
    kcl: kf.KCLayout, layers: Layers
) -> tuple[kf.KCell, kf.KCell, kf.KCell]:
    """c3 holds c2 as a real and a virtual instance; c2 holds c1 the same way."""
    c1 = kcl.kcell("flat_square")
    c1.shapes(layers.WG).insert(kf.kdb.DBox(1))
    c2 = kcl.kcell("flat_level1")
    (c2 << c1).dmovex(-10)
    c2.create_vinst(c1).dmovex(10)
    c3 = kcl.kcell("flat_level2")
    (c3 << c2).dmovey(10)
    c3.create_vinst(c2).dmovey(-10)
    return c1, c2, c3


def _centers(c: kf.KCell, layer: kf.kdb.LayerInfo) -> list[tuple[float, float]]:
    region = kf.kdb.Region(c.begin_shapes_rec(c.kcl.layer(layer))).merged()
    return sorted(
        (
            round(p.bbox().to_dtype(c.kcl.dbu).center().x, 3),
            round(p.bbox().to_dtype(c.kcl.dbu).center().y, 3),
        )
        for p in region.each()
    )


def test_flatten_keeps_nested_virtual_instances(
    kcl: kf.KCLayout, layers: Layers
) -> None:
    _, _, c3 = _square_cells(kcl, layers)
    c3.flatten()
    assert not c3.vinsts
    assert len(c3.insts) == 0
    assert _centers(c3, layers.WG) == [(-10, -10), (-10, 10), (10, -10), (10, 10)]


def test_flatten_keeps_virtual_instances_in_arrays(
    kcl: kf.KCLayout, layers: Layers
) -> None:
    _, c2, _ = _square_cells(kcl, layers)
    top = kcl.kcell("flat_array")
    top.create_inst(c2, na=2, nb=1, a=kf.kdb.Vector(0, 5000), b=kf.kdb.Vector(0, 0))
    top.create_inst(c2, kf.kdb.Trans(1, False, 100_000, 0))
    top.flatten()
    assert _centers(top, layers.WG) == [
        (-10, 0),
        (-10, 5),
        (10, 0),
        (10, 5),
        (100, -10),
        (100, 10),
    ]


def test_insert_into_flat_keeps_nested_virtual_instances(
    kcl: kf.KCLayout, layers: Layers
) -> None:
    _, _, c3 = _square_cells(kcl, layers)
    target = kcl.kcell("flat_target")
    kf.VInstance(c3, kf.kdb.DCplxTrans(1, 0, False, 100, 0)).insert_into_flat(target)
    assert _centers(target, layers.WG) == [
        (90, -10),
        (90, 10),
        (110, -10),
        (110, 10),
    ]
