import torch, types
from mdxnet_infer import MDX23CInference
eng = MDX23CInference.from_pretrained("drumsep-6stem", device="cpu")
m = eng.model.eval()
src = open(m.__class__.forward.__code__.co_filename).read()
class Core(torch.nn.Module):
    def __init__(s, m): super().__init__(); s.m = m
    def forward(s, spec):
        m = s.m
        mix = x = m.cac2cws(spec)
        first_conv_out = x = m.first_conv(x)
        x = x.transpose(-1, -2)
        enc = []
        for block in m.encoder_blocks:
            x = block.tfc_tdf(x); enc.append(x); x = block.downscale(x)
        x = m.bottleneck_block(x)
        for block in m.decoder_blocks:
            x = block.upscale(x); x = torch.cat([x, enc.pop()], 1); x = block.tfc_tdf(x)
        x = x.transpose(-1, -2)
        x = x * first_conv_out
        x = m.final_conv(torch.cat([mix, x], 1))
        x = m.cws2cac(x)
        b, c, f, t = x.shape
        return x.reshape(b, m.num_target_instruments, -1, f, t)
core = Core(m).eval()
spec = torch.randn(1, 4, 1024, 256)
with torch.no_grad():
    torch.onnx.export(core, (spec,), "drumsep.onnx", input_names=["spec"], output_names=["out"],
                      opset_version=17, dynamo=False)
print("ok", eng.config.training.instruments)
