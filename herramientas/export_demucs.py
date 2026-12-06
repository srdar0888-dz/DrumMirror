import sys, math, torch, numpy as np
from demucs.pretrained import get_model
m = get_model("htdemucs_ft").models[0].eval()   # especialista de drums
L = int(m.segment * m.samplerate)

class Core(torch.nn.Module):
    """HTDemucs sin STFT/ISTFT: entra la mezcla (tiempo) y su espectro (re/im en canales),
    sale el espectro de drums (re/im) y la rama de tiempo de drums."""
    def __init__(s, m): super().__init__(); s.m = m
    def forward(s, mix, mag):
        m = s.m; x = mag
        B, C, Fq, T = x.shape
        mean = x.mean(dim=(1, 2, 3), keepdim=True); std = x.std(dim=(1, 2, 3), keepdim=True)
        x = (x - mean) / (1e-5 + std)
        xt = mix
        meant = xt.mean(dim=(1, 2), keepdim=True); stdt = xt.std(dim=(1, 2), keepdim=True)
        xt = (xt - meant) / (1e-5 + stdt)
        saved, saved_t, lengths, lengths_t = [], [], [], []
        for idx, encode in enumerate(m.encoder):
            lengths.append(x.shape[-1]); inject = None
            if idx < len(m.tencoder):
                lengths_t.append(xt.shape[-1]); tenc = m.tencoder[idx]; xt = tenc(xt)
                if not tenc.empty: saved_t.append(xt)
                else: inject = xt
            x = encode(x, inject)
            if idx == 0 and m.freq_emb is not None:
                frs = torch.arange(x.shape[-2], device=x.device)
                emb = m.freq_emb(frs).t()[None, :, :, None].expand_as(x)
                x = x + m.freq_emb_scale * emb
            saved.append(x)
        if m.crosstransformer:
            if m.bottom_channels:
                b, c, f, t = x.shape
                x = x.reshape(b, c, f * t); x = m.channel_upsampler(x); x = x.reshape(b, -1, f, t)
                xt = m.channel_upsampler_t(xt)
            x, xt = m.crosstransformer(x, xt)
            if m.bottom_channels:
                x = x.reshape(b, -1, f * t); x = m.channel_downsampler(x); x = x.reshape(b, -1, f, t)
                xt = m.channel_downsampler_t(xt)
        for idx, decode in enumerate(m.decoder):
            skip = saved.pop(-1)
            x, pre = decode(x, skip, lengths.pop(-1))
            offset = m.depth - len(m.tdecoder)
            if idx >= offset:
                tdec = m.tdecoder[idx - offset]; length_t = lengths_t.pop(-1)
                if tdec.empty:
                    pre = pre[:, :, 0]; xt, _ = tdec(pre, None, length_t)
                else:
                    skip = saved_t.pop(-1); xt, _ = tdec(xt, skip, length_t)
        S = len(m.sources)
        x = x.view(B, S, -1, Fq, T) * std[:, None] + mean[:, None]
        xt = xt.view(B, S, -1, mix.shape[-1]) * stdt[:, None] + meant[:, None]
        k = m.sources.index("drums")
        return x[:, k], xt[:, k]

torch.backends.mha.set_fastpath_enabled(False)
core = Core(m).eval()
le = math.ceil(L / m.hop_length)
mix = torch.randn(1, 2, L); mag = torch.randn(1, 4, m.nfft // 2, le)
with torch.no_grad():
    torch.onnx.export(core, (mix, mag), sys.argv[1], input_names=["mix", "mag"],
                      output_names=["spec", "wave"], opset_version=17, dynamo=False)
print("ok", L, le)
