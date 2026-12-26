import torch
import torch.nn as nn
import torchvision.models as models
import torch.nn.functional as F

class SiameseNetwork(nn.Module):
    def __init__(self, pretrained=True):
        super(SiameseNetwork, self).__init__()
        if pretrained:
            try:
                self.cnn = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
            except Exception:
                self.cnn = models.resnet18(weights=None)
        else:
            self.cnn = models.resnet18(weights=None)
        self.cnn.fc = nn.Linear(self.cnn.fc.in_features, 256)

    def forward_once(self, x):
        return self.cnn(x)

    def forward(self, input1, input2):
        output1 = self.forward_once(input1)
        output2 = self.forward_once(input2)
        return output1, output2

def compute_distance(out1, out2):
    return F.pairwise_distance(out1, out2)
