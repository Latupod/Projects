import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader
import torchvision
import torchvision.datasets as datasets
import torchvision.transforms as transforms

import matplotlib.pyplot as plt
import numpy as np

from sklearn.metrics import confusion_matrix
import seaborn as sn
import pandas as pd

# Device configuration
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

# Hyper-parameters 
num_epochs = 3
batch_size = 4
learning_rate = 0.0006

# Datasets (set dset to 0 for MNIST and 1 for Fashion MNIST)
dset = 0
if dset == 0:
    training_dataset = datasets.MNIST(root="dataset/", train=True , transform=transforms.ToTensor() , download=True)
    testing_dataset = datasets.MNIST(root="dataset/", train=False , transform=transforms.ToTensor() , download=True)
    classes = ('0','1','2','3','4','5','6','7','8','9')
elif dset == 1:
    training_dataset = datasets.FashionMNIST(root="dataset/", train=True , transform=transforms.ToTensor() , download=True)
    testing_dataset = datasets.FashionMNIST(root="dataset/", train=False , transform=transforms.ToTensor() , download=True)
    classes = ('T-Shirt','Trouser','Pullover','Dress','Coat','Sandal','Shirt','Sneaker','Bag','Ankle Boot')

testing_loader = DataLoader(dataset=testing_dataset, batch_size=batch_size , shuffle=True)
training_loader = DataLoader(dataset=training_dataset, batch_size=batch_size , shuffle=True)



#Model
class ConvNet(nn.Module):
    def __init__(self):
        super(ConvNet, self).__init__()
        self.conv1 = nn.Conv2d(1, 6, 5)
        self.pool = nn.MaxPool2d(2, 2)
        self.conv2 = nn.Conv2d(6, 16, 5)
        self.fc = nn.Sequential(
            nn.Linear(16 * 4 * 4, 120),
            nn.ReLU(),
            nn.Linear(120, 84),
            nn.ReLU(),
            nn.Linear(84, 10)
        )

    def forward(self, x):
        # -> n, 1, 28, 28
        x = self.pool(F.relu(self.conv1(x)))  # -> n, 6, 12, 12
        x = self.pool(F.relu(self.conv2(x)))  # -> n, 16, 4, 4
        x = x.view(-1, 16 * 4 * 4)            # -> n, 256 (flatten)
        x = self.fc(x) # -> n, 120 -> n, 84 -> n, 10
        return x


model = ConvNet().to(device)

#Loss function
criterion = nn.CrossEntropyLoss()
#Optimiser
optimiser = torch.optim.Adam(model.parameters(),lr=learning_rate)

print("Start Training")

n_total_steps = len(training_loader)
for epoch in range(num_epochs):
    for i, (images, labels) in enumerate(training_loader):
        # original shape: [4, 1, 28, 28] = 4, 1, 784
        # input_layer: 1 input channels, 6 output channels, 5 kernel size
        images = images.to(device)
        labels = labels.to(device)

        # Forward pass
        outputs = model(images)
        loss = criterion(outputs, labels)

        # Backward and optimize
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()

        if (i+1) % 5000 == 0: #change to 3000 if you want to see more iterations of steps
            print (f'Epoch [{epoch+1}/{num_epochs}], Step [{i+1}/{n_total_steps}], Loss: {loss.item():.4f}')

print('Finished Training')

with torch.no_grad():
    n_correct = 0
    n_samples = 0
    n_class_correct = [0 for i in range(10)]
    n_class_samples = [0 for i in range(10)]
    predicted_list = []
    target_list = []
    for images, labels in testing_loader:
        images = images.to(device)
        labels = labels.to(device)
        outputs = model(images)
        predicted = torch.argmax(outputs, 1) #Take the index of max value in each tensor across dimension 1 
        n_samples += labels.size(0)
        n_correct += (predicted == labels).sum()

        for i in range(batch_size):
            label = labels[i]
            pred = predicted[i]
            if (label == pred):
                n_class_correct[label] += 1
            n_class_samples[label] += 1

        #Below me playing around with different lines of relatively similar code
        #Note torch.exp is actually not necessary as have not used a final LogSoftmax layer in model
        
        #outputs = (torch.max(torch.exp(outputs), 1)[1]).detach().cpu().numpy()
        #print(type(outputs))

        outputs = predicted.detach().cpu().numpy()
        predicted_list.extend(outputs) 
        
        labels = labels.detach().cpu().numpy()
        target_list.extend(labels) 

    acc = 100 * n_correct / n_samples
    print(f'Accuracy of the network: {acc:.4f} %')

    for i in range(10):
        acc = 100 * n_class_correct[i] / n_class_samples[i]
        print(f'Accuracy of {classes[i]}: {acc:.2f} %')

    #Confusion Matrix with Heatmap
    cf_matrix = confusion_matrix(target_list, predicted_list)
    df_cm = pd.DataFrame(cf_matrix / np.sum(cf_matrix, axis=1)[:, None], index = [i for i in classes],
                        columns = [i for i in classes])
    plt.figure(figsize = (12,7))
    sn.heatmap(df_cm, annot=True)
    plt.show()
    #plt.savefig('output.png')