"""Guarda los pesos grandes en float16 y los vuelve a float32 al cargar (Cast).
Las cuentas se siguen haciendo en float32: solo cambia el redondeo de los pesos."""
import sys, numpy as np, onnx
from onnx import helper, numpy_helper, TensorProto
m = onnx.load(sys.argv[1])
g = m.graph
nuevos_nodos, n = [], 0
for init in list(g.initializer):
    if init.data_type != TensorProto.FLOAT:
        continue
    a = numpy_helper.to_array(init)
    if a.size < 1024:
        continue
    nombre = init.name
    h = numpy_helper.from_array(a.astype(np.float16), nombre + "_fp16")
    g.initializer.remove(init); g.initializer.append(h)
    nuevos_nodos.append(helper.make_node("Cast", [nombre + "_fp16"], [nombre], to=TensorProto.FLOAT))
    n += a.size
for nd in reversed(nuevos_nodos):
    g.node.insert(0, nd)
onnx.save(m, sys.argv[2])
print("pesos a fp16:", n)
