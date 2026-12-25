import json, os, tempfile, unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock
import sync

HOY = date(2026, 12, 22)
def pasos(f): return [{"date": str(HOY - timedelta(days=n)), "steps": f(n)} for n in range(0, 20)]

class T(unittest.TestCase):
    def test_avisa_si_baja_a_menos_de_la_mitad(self):
        self.assertIn("1000", sync.aviso_pasos(pasos(lambda n: 1000 if n <= 3 else 4000), HOY))
    def test_no_avisa_en_rutina_normal_ni_por_hoy_incompleto(self):
        self.assertIsNone(sync.aviso_pasos(pasos(lambda n: 10 if n == 0 else 4000), HOY))
    def test_no_avisa_sin_historico(self):
        self.assertIsNone(sync.aviso_pasos(pasos(lambda n: 1)[:6], HOY))
    def test_fallo_no_avanza_la_fecha_y_no_duplica(self):
        bd = sync.abrir_bd(":memory:")
        with mock.patch.object(sync, "exportar", return_value=[{"epoch_s": 1, "date": "x"}]):
            self.assertEqual(sync.sincronizar(bd, HOY), []); sync.sincronizar(bd, HOY)
        self.assertEqual(len(sync.leer(bd, "steps")), 1)
        with mock.patch.object(sync, "exportar", side_effect=RuntimeError("caído")) as m:
            self.assertEqual(len(sync.sincronizar(bd, HOY + timedelta(days=9))), 7)
        self.assertEqual(bd.execute("select distinct dia from sincronizado").fetchall(), [(str(HOY),)])

class Avisos(unittest.TestCase):
    def setUp(self):
        self.bd, self.env = sync.abrir_bd(":memory:"), []
        self.bd.execute("insert into registros values('heart_rate',1000,'{}')")
    def ronda(self, ahora, errores=(), ok=True):
        sync.avisar(self.bd, list(errores), HOY, ahora, lambda t: self.env.append(t) or ok)
    def test_avisa_una_vez_y_de_nuevo_si_reaparece(self):
        dia = 90000
        self.ronda(2000); self.assertEqual(len(self.env), 0)
        self.ronda(dia); self.ronda(dia + 3600); self.assertEqual(len(self.env), 1)
        self.bd.execute(f"insert into registros values('heart_rate',{dia + 4000},'{{}}')")
        self.ronda(dia + 5000); self.ronda(dia * 3); self.assertEqual(len(self.env), 2)
    def test_reintenta_si_telegram_falla(self):
        self.ronda(90000, ok=False); self.ronda(93600); self.ronda(97200)
        self.assertEqual(len(self.env), 2)
    def test_error_suelto_no_molesta(self):
        self.ronda(2000, ["x"]); self.assertEqual(self.env, [])
        self.ronda(2000 + 3 * 3600, ["x"]); self.assertEqual(len(self.env), 1)

class ActualizarAhora(unittest.TestCase):
    def test_turno(self):
        import server
        t = server.Turno()
        t.pedir(1000); self.assertTrue(t.en_marcha and t.pedido.is_set())
        t.empezar(); t.pedir(1001); self.assertFalse(t.pedido.is_set())
        t.terminar(1010); t.pedir(1020); self.assertFalse(t.en_marcha or t.pedido.is_set())
        t.pedir(1010 + server.DESCANSO); self.assertTrue(t.pedido.is_set())

class Sesion(unittest.TestCase):
    def test_freno(self):
        import server
        f = server.Freno()
        for _ in range(server.MAX_POR_IP):
            self.assertIs(f.intentar("a", False, 0), False)
        self.assertIsNone(f.intentar("a", True, 1))
        self.assertIs(f.intentar("b", True, 1), True)
        self.assertIs(f.intentar("a", True, server.VENTANA + 1), True)
        for n in range(server.MAX_TOTAL):
            f.intentar(f"ip{n}", False, 9000)
        self.assertIsNone(f.intentar("nueva", True, 9001))
    def test_firma(self):
        import server
        v = server.firmar(100, b"k")
        self.assertTrue(server.valida(v, b"k", 50))
        for malo, llave, ahora in [(v, b"k", 101), (v, b"otra", 50), ("999" + v[3:], b"k", 50), ("", b"k", 0), ("ñ.x", b"k", 0)]:
            self.assertFalse(server.valida(malo, llave, ahora))

if __name__ == "__main__": unittest.main()
