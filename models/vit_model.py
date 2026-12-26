import torch
import torch.nn as nn
from transformers import ViTModel

class ViTModelExtractor(nn.Module):
    def __init__(self):
        super(ViTModelExtractor, self).__init__()
        
        self.vit = ViTModel.from_pretrained("google/vit-base-patch16-224")
        self.fc = nn.Linear(768, 256)

    def forward(self, x):
        outputs = self.vit(x)
        
        # CLS token representation
        cls_token = outputs.last_hidden_state[:, 0, :]
        
        x = self.fc(cls_token)
        return x
