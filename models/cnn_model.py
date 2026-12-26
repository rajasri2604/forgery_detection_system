import torch
import torch.nn as nn
import torchvision.models as models

class CNNModel(nn.Module):
    def __init__(self):
        super(CNNModel, self).__init__()
        
        base_model = models.resnet18(pretrained=True)
        
        # Remove final classification layer
        self.features = nn.Sequential(*list(base_model.children())[:-1])
        
        # Feature dimension = 512 for ResNet18
        self.fc = nn.Linear(512, 256)

    def forward(self, x):
        x = self.features(x)
        x = x.view(x.size(0), -1)   # Flatten
        x = self.fc(x)
        return x
