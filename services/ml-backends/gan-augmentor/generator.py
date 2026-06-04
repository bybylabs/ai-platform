"""
CycleGAN ResNet 生成器，与 junyanz/pytorch-CycleGAN-and-pix2pix 官方权重格式兼容。
输入/输出：3 通道 RGB，值域 [-1, 1]（需在调用前后 normalize/denormalize）。
"""
import torch
import torch.nn as nn


class ResnetBlock(nn.Module):
    def __init__(self, dim: int, use_bias: bool = True):
        super().__init__()
        self.block = nn.Sequential(
            nn.ReflectionPad2d(1),
            nn.Conv2d(dim, dim, kernel_size=3, bias=use_bias),
            nn.InstanceNorm2d(dim),
            nn.ReLU(inplace=True),
            nn.ReflectionPad2d(1),
            nn.Conv2d(dim, dim, kernel_size=3, bias=use_bias),
            nn.InstanceNorm2d(dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.block(x)


class ResnetGenerator(nn.Module):
    """与 junyanz CycleGAN 官方实现兼容的 ResNet 生成器（ngf=64，n_blocks=9）。"""

    def __init__(self, input_nc: int = 3, output_nc: int = 3, ngf: int = 64, n_blocks: int = 9):
        super().__init__()
        use_bias = True  # InstanceNorm 配合 bias=True

        layers: list[nn.Module] = [
            nn.ReflectionPad2d(3),
            nn.Conv2d(input_nc, ngf, kernel_size=7, bias=use_bias),
            nn.InstanceNorm2d(ngf),
            nn.ReLU(inplace=True),
        ]

        # 下采样
        n_down = 2
        for i in range(n_down):
            mult = 2 ** i
            layers += [
                nn.Conv2d(ngf * mult, ngf * mult * 2, kernel_size=3, stride=2, padding=1, bias=use_bias),
                nn.InstanceNorm2d(ngf * mult * 2),
                nn.ReLU(inplace=True),
            ]

        # ResNet 块
        mult = 2 ** n_down
        for _ in range(n_blocks):
            layers.append(ResnetBlock(ngf * mult, use_bias=use_bias))

        # 上采样
        for i in range(n_down):
            mult = 2 ** (n_down - i)
            layers += [
                nn.ConvTranspose2d(ngf * mult, ngf * mult // 2, kernel_size=3, stride=2,
                                   padding=1, output_padding=1, bias=use_bias),
                nn.InstanceNorm2d(ngf * mult // 2),
                nn.ReLU(inplace=True),
            ]

        layers += [nn.ReflectionPad2d(3), nn.Conv2d(ngf, output_nc, kernel_size=7), nn.Tanh()]
        self.model = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.model(x)


def load_generator(weights_path: str) -> ResnetGenerator:
    """加载预训练权重，返回 eval 模式的生成器。"""
    gen = ResnetGenerator()
    state = torch.load(weights_path, map_location="cpu")
    # junyanz 权重可能直接是 state_dict 或包含在 'model' 键中
    if "model" in state:
        state = state["model"]
    gen.load_state_dict(state)
    gen.eval()
    return gen
