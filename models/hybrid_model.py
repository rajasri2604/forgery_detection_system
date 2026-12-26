import torch
import torch.nn as nn
from models.cnn_model import CNNModel
from models.vit_model import ViTModelExtractor

class HybridModel(nn.Module):
    def __init__(self):
        super(HybridModel, self).__init__()
        
        self.cnn = CNNModel()
        self.vit = ViTModelExtractor()
        
        # Combine 256 + 256 = 512
        self.classifier = nn.Sequential(
            nn.Linear(512, 256),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(256, 2)   # Genuine / Forged
        )

    def forward(self, x):
        cnn_features = self.cnn(x)
        vit_features = self.vit(x)
        
        combined = torch.cat((cnn_features, vit_features), dim=1)
        
        output = self.classifier(combined)
        return output
