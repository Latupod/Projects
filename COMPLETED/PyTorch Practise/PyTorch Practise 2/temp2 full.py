import torch
import torch.nn as nn
import torchvision.models as models
from filterpy.kalman import KalmanFilter
import numpy as np

class PerimeterPredictor(nn.Module):
    def __init__(self, pretrained=True):
        super(PerimeterPredictor, self).__init__()
        self.pattern_cnn = models.resnet18(pretrained=pretrained)
        self.scale_cnn = models.resnet18(pretrained=pretrained)
        self.pattern_cnn = nn.Sequential(*list(self.pattern_cnn.children())[:-1])  
        self.scale_cnn = nn.Sequential(*list(self.scale_cnn.children())[:-1])      

        #  fc
        self.fc = nn.Sequential(
            nn.Linear(512 + 512 + 1, 256),  
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(128, 1)  # Predict perr
        )

    def forward(self, pattern_img, scale_img, scale_length):
        pattern_feat = self.pattern_cnn(pattern_img).squeeze(-1).squeeze(-1)  # (B, 512)
        scale_feat = self.scale_cnn(scale_img).squeeze(-1).squeeze(-1)        # (B, 512)
        combined = torch.cat((pattern_feat, scale_feat, scale_length), dim=1)  # (B, 1025)
        out = self.fc(combined)  # (B, 1)
        return out

class KalmanSmoother:
    def __init__(self):
        self.kf = KalmanFilter(dim_x=2, dim_z=1)
        self.kf.x = np.array([[0.], [0.]])       
        self.kf.F = np.array([[1., 1.],          
                              [0., 1.]])
        self.kf.H = np.array([[1., 0.]])       
        self.kf.P *= 1000.                       
        self.kf.R = 5.                           # Measurment noise
        self.kf.Q = np.array([[1., 0.],          # Process noise
                              [0., 1.]])

    def update(self, measurement):
        self.kf.predict()
        self.kf.update(np.array([[measurement]]))
        return self.kf.x[0][0]  #  smooth peri


def predict_with_kalman(model, kalman, pattern_img, scale_img, scale_length):

    model.eval()
    with torch.no_grad():
        raw = model(pattern_img, scale_img, scale_length)
        raw_perimeter = raw.item()

    smoothed_perimeter = kalman.update(raw_perimeter)

    return raw_perimeter, smoothed_perimeter



if __name__ == "__main__":
    
    model = PerimeterPredictor(pretrained=True)
    kalman = KalmanSmoother()

  
    pattern_img = torch.randn(1, 3, 224, 224)  
    scale_img = torch.randn(1, 3, 224, 224)    
    scale_length = torch.tensor([[5.0]])       

   
    raw, smooth = predict_with_kalman(model, kalman, pattern_img, scale_img, scale_length)