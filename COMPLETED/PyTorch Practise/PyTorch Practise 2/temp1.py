import torch 
import torch.nn as nn
import torch.optim as optim
import torch.nn.functional as F
from torch.utils.data import DataLoader
import torchvision.datasets as datasets
import torchvision.transforms as transforms

class CNN(nn.Module):
    def __init__(self, *args, **kwargs):
        super(CNN,self).__init__(*args, **kwargs)
        self.conv1 = nn.Conv2d(3,3,3,2,True)
        self.pool1 = nn.MaxPool2d(2,2)
        self.conv1 = nn.Conv2d(5,3,5,2,True)
        self.fc = nn.Sequential(
            nn.Linear(28*28, 512),
            nn.ReLU(),
            nn.Linear(512, 512),
            nn.ReLU(),
            nn.Linear(512, 10)
            )

    def forward(self,x):
        x = self.fc(x)

input_size = 784
num_classes = 10
learning_rate = 0.001
batch_size = 64
num_epochs = 1

training_dataset = datasets.FashionMNIST(root="dataset/", train=True , transform=transforms.ToTensor() , download=True)
training_loader = DataLoader(dataset=training_dataset, batch_size=batch_size , shuffle=True)
testing_dataset = datasets.FashionMNIST(root="dataset/", train=False , transform=transforms.ToTensor() , download=True)
testing_loader = DataLoader(dataset=testing_dataset, batch_size=batch_size , shuffle=True)

device =  torch.accelerator.current_accelerator().type if torch.accelerator.is_available() else "cpu"

model = CNN().to(device)

loss_function = nn.CrossEntropyLoss()
optimiser = optim.Adam(model.parameters(),lr=learning_rate)

for epoch in range(num_epochs):
    for batch,(data,targets) in enumerate(training_loader):
        data = data.to(device=device)
        targets = targets.to(device=device)
        
        data = data.reshape(data.shape[0], -1)
        
        scores = model(data)
        loss = loss_function(scores,targets)

        optimiser.zero_grad()
        loss.backward()

        optimiser.step()

def check_accuracy(loader,model):
    if loader.dataset.train:
        print("Checking in training data")
    else:
        print("Checking on testing data")

    num_correct = 0
    num_samples = 0
    model.eval()

    with torch.no_grad():
        for x,y in loader:
            x = x.to(device=device)
            y = y.to(device=device)
            x = x.reshape(x.shape[0], -1)
        
            scores = model(x)
            _,predictions = scores.max(1)
            num_correct += (predictions == y).sum()
            num_samples += predictions.size(0)
        print(f"Got {num_correct} / {num_samples} with accuracy {(float(num_correct)/float(num_samples))*100:.2f}")
    
    model.train()

check_accuracy(training_loader,model)
check_accuracy(testing_loader,model)